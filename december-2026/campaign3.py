#!/usr/bin/env python3
"""December 2026 campaign for P1 (answers the TMC reviews). Runs on the Pi, one run at a time.

Blocks (run in the order given to --blocks):
  E0  recalibrate (calib3.py): idle/soak temperatures, slope, per-model duty curves
  P   budget probes: admission, hetero, Poisson, high load, tight cap, 2 reps
      (with E3's admission runs these give the equilibrium budget X* at both caps)
  E3  request shedding vs duty throttling: shed / admission / equal x med, high,
      extreme x 4 reps, primary cap, PMIC power sampled at about 10 Hz
  E1  unequal demand: profiles chosen by the pre-registered rule in predict_e1.py
      from the measured X*; convex(demand utility) / matched / admission / equal
      x profiles A (asymmetric) and B (symmetric control) x primary, tight x 4 reps
  E2  integral feedback: admission, seed factor {1.0, 1.3} x ki {0.05, 0} x med,
      high x 4 reps, hetero, primary cap
Every run waits at a start-temperature gate first (SoC at or below idle + 2 C,
up to 20 min; the start temperature and the wait are logged). Within each
replication the run order is shuffled with a fixed seed; a matched run is always
placed after the convex run it replays. Resumable: finished runs carry _DONE.
"""
import argparse, itertools, json, os, random, subprocess, sys, time

HOME = os.path.expanduser("~")
T3 = f"{HOME}/thermal3"
LOGS = f"{T3}/logs"
CG = "/sys/fs/cgroup/thermal2"
PY = "/usr/bin/python3"  # the September venv is gone; versions are logged in ENV.txt
MODELS = {
    "mnv2": f"{HOME}/multi_constraint_edge_inference/models/mobilenetv2.onnx",
    "resnet18": f"{HOME}/multi_constraint_edge_inference/models/resnet18.onnx",
    "squeezenet": f"{HOME}/multi_constraint_edge_inference/models/squeezenet.onnx",
}
HETERO = ["mnv2", "resnet18", "squeezenet"]
HOMO = ["mnv2", "mnv2", "mnv2"]
LOAD_FRACS = {"low": 0.3, "med": 0.5, "high": 0.7, "extreme": 1.0}
DUR = 180
GAP = 10
REPS = (1, 2, 3, 4)
GATE_ABOVE_IDLE = 2.0
GATE_MAX_S = 1200
RHO_TARGET = 0.8   # convex demand utility caps each tenant at lambda_i / RHO_TARGET

POWER_LOOP = r"""
while true; do
  printf '%s,' "$(date +%s.%N)"
  vcgencmd pmic_read_adc 2>/dev/null | awk '
    /current\(/{split($0,a,"="); c[$1]=a[2]+0}
    /volt\(/{split($0,a,"="); v[$1]=a[2]+0}
    END{p=0; for(k in c){ n=k; sub(/_A$/,"",n); vk=n"_V"; if(vk in v) p+=c[k]*v[vk]} print p}'
  sleep 0.1
done > "$1"
"""


def log(msg):
    line = f"[{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}] {msg}"
    print(line, flush=True)
    with open(f"{T3}/CAMPAIGN.log", "a") as f:
        f.write(line + "\n")


def read_temp():
    return int(open("/sys/class/thermal/thermal_zone0/temp").read()) / 1000.0


def caps_from(calib):
    lo, hi = calib["idle_temp_c"], calib["soak_temp_c"]
    band = lambda f: round(lo + f * (hi - lo), 1)
    return {"primary": band(0.60), "tight": band(0.35)}


def rid(r):
    parts = [r["block"], r.get("profile", r["mix"]), r["arrival"], r["load"], r["mode"]]
    if r.get("cap_name", "primary") != "primary":
        parts.append(r["cap_name"])
    if "floor" in r:
        parts.append(f"floor{int(r['floor'] * 100)}")
    if r.get("dur", 180) != 180:
        parts.append(f"dur{r['dur']}")
    if "period" in r:
        parts.append(f"per{r['period'] // 1000}ms")
    if "ki" in r:
        parts.append(f"seed{r['seed_factor']:.1f}_ki{r['ki']:.2f}".replace(".", "p"))
    return "_".join(parts) + f"_r{r['rep']}"


def partner(r):
    return rid(dict(r, mode="convex"))


def matrix(block, caps, profiles=None):
    runs = []
    if block == "P":
        for rep in (1, 2):
            runs.append(dict(block="P", mix="hetero", arrival="poisson", load="high",
                             mode="admission", cap_name="tight", t_cap=caps["tight"], rep=rep))
    elif block == "E3":
        for mode, load, rep in itertools.product(("shed", "admission", "equal"),
                                                 ("med", "high", "extreme"), REPS):
            runs.append(dict(block="E3", mix="hetero", arrival="poisson", load=load, mode=mode,
                             cap_name="primary", t_cap=caps["primary"], rep=rep, power=True))
    elif block == "E2":
        for sf, ki, load, rep in itertools.product((1.0, 1.3), (0.05, 0.0), ("med", "high"), REPS):
            runs.append(dict(block="E2", mix="hetero", arrival="poisson", load=load,
                             mode="admission", cap_name="primary", t_cap=caps["primary"],
                             rep=rep, seed_factor=sf, ki=ki))
    elif block == "E1":
        for pname, cap_name, mode, rep in itertools.product(
                ("A", "B"), ("primary", "tight"), ("convex", "matched", "admission", "equal"), REPS):
            prof = profiles[cap_name][pname]
            runs.append(dict(block="E1", mix="hetero", profile=f"prof{pname}", arrival="poisson",
                             load="custom", mode=mode, cap_name=cap_name, t_cap=caps[cap_name],
                             rep=rep, fracs=prof["fracs"]))
    elif block == "E4":
        # mechanism test for the E1 result: cpu.max period 100 ms vs 10 ms, primary cap, E1's profiles
        for pname, per, mode, rep in itertools.product(("A", "B"), (100000, 10000),
                                                       ("convex", "matched", "admission"), REPS):
            prof = profiles["primary"][pname]
            runs.append(dict(block="E4", mix="hetero", profile=f"prof{pname}", arrival="poisson",
                             load="custom", mode=mode, cap_name="primary", t_cap=caps["primary"],
                             rep=rep, fracs=prof["fracs"], period=per))
    elif block == "E5":
        # E1 repeated with a 10 ms cpu.max period (convex, matched, admission), both caps, both profiles
        for pname, cap_name, mode, rep in itertools.product(
                ("A", "B"), ("primary", "tight"), ("convex", "matched", "admission"), REPS):
            prof = profiles[cap_name][pname]
            runs.append(dict(block="E5", mix="hetero", profile=f"prof{pname}", arrival="poisson",
                             load="custom", mode=mode, cap_name=cap_name, t_cap=caps[cap_name],
                             rep=rep, fracs=prof["fracs"], period=10000))
    elif block == "E6":
        # generality of shedding vs throttling: homogeneous mix, on-off arrivals, tight cap
        for load, mode, rep in itertools.product(("med", "high", "extreme"), ("shed", "admission"), (1, 2, 3)):
            runs.append(dict(block="E6", mix="homo", arrival="poisson", load=load, mode=mode,
                             cap_name="primary", t_cap=caps["primary"], rep=rep))
        for load, mode, rep in itertools.product(("med", "high"), ("shed", "admission"), (1, 2, 3)):
            runs.append(dict(block="E6", mix="hetero", arrival="onoff", load=load, mode=mode,
                             cap_name="primary", t_cap=caps["primary"], rep=rep))
        for load, mode, rep in itertools.product(("high", "extreme"), ("shed", "admission", "equal"), (1, 2, 3)):
            runs.append(dict(block="E6", mix="hetero", arrival="poisson", load=load, mode=mode,
                             cap_name="tight", t_cap=caps["tight"], rep=rep))
    elif block == "E7":
        # per-tenant allocation enforced by shedding instead of quotas (no quota quantization)
        for pname, mode, rep in itertools.product(("A", "B"), ("shedconvex", "shed"), REPS):
            prof = profiles["primary"][pname]
            runs.append(dict(block="E7", mix="hetero", profile=f"prof{pname}", arrival="poisson",
                             load="custom", mode=mode, cap_name="primary", t_cap=caps["primary"],
                             rep=rep, fracs=prof["fracs"]))
    elif block == "E8":
        # 600 s horizon: do throttled tails keep growing (censoring) while shed tails stay flat?
        for mode, rep in itertools.product(("shed", "admission", "equal"), (1, 2)):
            runs.append(dict(block="E8", mix="hetero", arrival="poisson", load="high", mode=mode,
                             cap_name="primary", t_cap=caps["primary"], rep=rep, dur=600, power=True))
    elif block == "E9":
        # post-hoc mechanism from E4/E7: duty throttling stretches each request by 1/x, so a 2.5x
        # latency SLA needs x >= 0.4 whatever the load; CONVEX with that floor vs ADMISSION, MATCHED
        for pname, mode, rep in itertools.product(("A", "B"), ("convex", "matched", "admission"), REPS):
            prof = profiles["primary"][pname]
            r = dict(block="E9", mix="hetero", profile=f"prof{pname}", arrival="poisson", load="custom",
                     mode=mode, cap_name="primary", t_cap=caps["primary"], rep=rep, fracs=prof["fracs"])
            if mode == "convex":
                r["floor"] = 0.4
            runs.append(r)
    return runs


def order(runs, seed):
    out = []
    for rep in sorted({r["rep"] for r in runs}):
        these = [r for r in runs if r["rep"] == rep]
        rng = random.Random(seed * 100 + rep)
        rng.shuffle(these)
        first = [r for r in these if r["mode"] != "matched"]
        out += first + [r for r in these if r["mode"] == "matched"]
    return out


def gate(calib):
    target = calib["idle_temp_c"] + GATE_ABOVE_IDLE
    t0 = time.time()
    while read_temp() > target and time.time() - t0 < GATE_MAX_S:
        time.sleep(5)
    return read_temp(), time.time() - t0, read_temp() <= target


def execute(r, calib):
    d = f"{LOGS}/{rid(r)}"
    if os.path.exists(f"{d}/_DONE"):
        return "skip"
    os.makedirs(d, exist_ok=True)
    t_start, waited, gated = gate(calib)
    dur = r.get("dur", DUR)
    models = HOMO if r["mix"] == "homo" else HETERO
    fracs = r.get("fracs") or {m: LOAD_FRACS[r["load"]] for m in models}
    rates = {m: calib["models"][m]["solo_rate"] * fracs[m] for m in models}
    cfg = {**r, "run_id": rid(r), "duration": dur, "rates": rates, "models": models,
           "start_temp_c": t_start, "gate_wait_s": round(waited, 1), "gate_ok": gated,
           "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(cfg, open(f"{d}/config.json", "w"), indent=1)

    shed_dir = f"{d}/shed" if r["mode"] in ("shed", "shedconvex") else None
    if shed_dir:
        os.makedirs(shed_dir, exist_ok=True)
    power = None
    if r.get("power"):
        power = subprocess.Popen(["bash", "-c", POWER_LOOP, "_", f"{d}/power.csv"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
    tenants = []
    for i, m in enumerate(models):
        cmd = [PY, f"{T3}/tenant3.py", "--model", MODELS[m], "--tenant-id", f"t{i}_{m}",
               "--arrival", r["arrival"], "--rate", str(rates[m]), "--duration", str(dur + 5),
               "--seed", str(100 * r["rep"] + i), "--output", f"{d}/latency_t{i}_{m}.csv"]
        if shed_dir:
            cmd += ["--shed-rate-file", f"{shed_dir}/t{i}.rate"]
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        subprocess.run(["sudo", "tee", f"{CG}/t{i}/cgroup.procs"], input=str(p.pid), text=True,
                       stdout=subprocess.DEVNULL)
        tenants.append(p)
    time.sleep(2)
    ctrl = [PY, f"{T3}/controller3.py", "--mode", r["mode"], "--calib", f"{T3}/calib.json",
            "--models", *models, "--t-cap", str(r["t_cap"]), "--duration", str(dur),
            "--output", f"{d}/controller.csv"]
    if r["mode"] == "matched":
        ctrl += ["--replay", f"{LOGS}/{partner(r)}/controller.csv"]
    if "period" in r:
        ctrl += ["--period-us", str(r["period"])]
    if "floor" in r:
        ctrl += ["--duty-floor", str(r["floor"])]
    if r["mode"] in ("convex", "shedconvex") and r["block"] in ("E1", "E4", "E5", "E7", "E9"):
        ctrl += ["--utility", "demand", "--demand",
                 *[f"{rates[m] / RHO_TARGET:.4f}" for m in models]]
    if "ki" in r:
        ctrl += ["--ki", str(r["ki"]), "--seed-factor", str(r["seed_factor"])]
    if shed_dir:
        ctrl += ["--shed-dir", shed_dir]
    c = subprocess.run(ctrl, capture_output=True, text=True)
    if c.returncode != 0:
        open(f"{d}/controller.err", "w").write(c.stdout + c.stderr)
    for p in tenants:
        try:
            p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            p.terminate()
    if power:
        os.killpg(power.pid, 15)
    ok = c.returncode == 0 and all(os.path.getsize(f"{d}/latency_t{i}_{m}.csv") > 200
                                   for i, m in enumerate(models))
    if ok:
        open(f"{d}/_DONE", "w").write("ok\n")
    return f"{'ok' if ok else 'FAIL'} start={t_start:.1f}C wait={waited:.0f}s gate_ok={gated}"


def setup_cgroups():
    for i in range(3):
        os.makedirs(f"{CG}/t{i}", exist_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", default="E0,P,E3,E1,E2")
    ap.add_argument("--dry", action="store_true", help="one 30 s run per mode, no gate")
    args = ap.parse_args()
    global DUR, LOGS
    if args.dry:
        LOGS = f"{T3}/logs_dry"
    os.makedirs(LOGS, exist_ok=True)
    setup_cgroups()
    if args.dry:
        calib = json.load(open(f"{T3}/calib.json"))
        caps = caps_from(calib)
        DUR = 30
        prof = {"fracs": {"mnv2": 0.9, "squeezenet": 0.5, "resnet18": 0.15}}
        for mode in ("convex", "matched", "admission", "equal", "shed"):
            r = dict(block="DRY", mix="hetero", arrival="poisson", load="custom", mode=mode,
                     cap_name="primary", t_cap=caps["primary"], rep=1, fracs=prof["fracs"],
                     power=(mode == "shed"))
            if mode == "convex":
                r["block"] = "E1"; r["profile"] = "DRYA"
            if mode == "matched":
                r["block"] = "E1"; r["profile"] = "DRYA"
            log(f"dry {rid(r)}: {execute(r, dict(calib, idle_temp_c=200))}")
        r = dict(block="DRY", mix="hetero", arrival="poisson", load="med", mode="admission",
                 cap_name="primary", t_cap=caps["primary"], rep=1, seed_factor=1.3, ki=0.0)
        log(f"dry {rid(r)}: {execute(r, dict(calib, idle_temp_c=200))}")
        return
    for block in args.blocks.split(","):
        if block == "E0":
            if os.path.exists(f"{T3}/calib.json"):
                log("E0: calib.json exists, skipping recalibration")
            else:
                log("E0: calibrating")
                subprocess.run([PY, f"{T3}/calib3.py"], check=True)
            continue
        calib = json.load(open(f"{T3}/calib.json"))
        caps = caps_from(calib)
        profiles = None
        if block in ("E1", "E4", "E5", "E7", "E9"):
            pf = f"{T3}/e1_profiles.json"
            if not os.path.exists(pf):
                log("E1: writing pre-registered profiles from the measured budgets")
                subprocess.run([PY, f"{T3}/predict_e1.py", "--write"], check=True)
            profiles = json.load(open(pf))["profiles"]
        runs = order(matrix(block, caps, profiles), seed={"P": 1, "E3": 3, "E1": 11, "E2": 2, "E4": 4, "E5": 5, "E6": 6, "E7": 7, "E8": 8, "E9": 9}[block])
        log(f"{block}: {len(runs)} runs, caps {caps}")
        for k, r in enumerate(runs, 1):
            t0 = time.time()
            st = execute(r, calib)
            log(f"{block} [{k}/{len(runs)}] {rid(r)}: {st} ({time.time() - t0:.0f}s)")
            if not st.startswith("skip"):
                time.sleep(GAP)
    log("ALL BLOCKS DONE")
    open(f"{T3}/ALL_DONE", "w").write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


if __name__ == "__main__":
    main()
