#!/usr/bin/env python3
"""Block HR of the December 2026 campaign: Block H rerun under a verified performance governor
(PREREG.md note of 25 Dec 2026, "Block HR"). Derived from campaign3f.py; the tenants, generator,
controller, arms, cells, arrival seeds (100 x rep + tenant), replications and run-order rule
(seed 13, shuffled within each replication) are those of Block H. Differences:
  - before every run the cpufreq governor of every policy is set to "performance" and read back;
    the governor and the current frequency are logged once per second during the run
    (governor.csv) and read back after it; if the governor is not "performance" at any point,
    the run gets no _DONE, ABORT is written and the campaign stops
  - for SHED (fixed clock) every logged second must be at 2400 MHz, and for DVFSDROP the current
    frequency must equal the ceiling within 50 MHz in at least 98% of seconds; otherwise the same abort
  - logs go to ~/blockhr/logs and ~/blockhr/CAMPAIGN.log; scripts and calib.json are frozen
    copies in ~/blockhr

Usage: campaign3hr.py   (runs block HR only)
"""
import argparse, glob, itertools, json, os, random, subprocess, threading, time

HOME = os.path.expanduser("~")
T3 = f"{HOME}/blockhr"
LOGS = f"{T3}/logs"
CG = "/sys/fs/cgroup/thermal2"
PY = "/usr/bin/python3"
MAXF = "/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq"
CURF = "/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq"
MODELS = {
    "mnv2": f"{HOME}/multi_constraint_edge_inference/models/mobilenetv2.onnx",
    "resnet18": f"{HOME}/multi_constraint_edge_inference/models/resnet18.onnx",
    "squeezenet": f"{HOME}/multi_constraint_edge_inference/models/squeezenet.onnx",
}
HETERO = ["mnv2", "resnet18", "squeezenet"]
HOMO = ["mnv2", "mnv2", "mnv2"]
LOAD_FRACS = {"med": 0.5, "high": 0.7, "extreme": 1.0}
DUR = 180
GAP = 10
GATE_ABOVE_IDLE = 2.0
GATE_MAX_S = 1200
K_SLA = 2.5
# Measured co-located capacity (req/s) per tenant: mean completions per second of the four
# E3 uncapped runs at extreme load (per-tenant completed requests / 165 s window). SHEDNOCAP
# admits 0.9 of it, so its queues stay below saturation.
COLOC_CAP = {"mnv2": 19.87, "resnet18": 5.11, "squeezenet": 21.92}
NOCAP_FRAC = 0.9
ARM_MODE = {"UNCAPPED": "equal", "SPLITDUTY": "admission", "SPLITDUTYDROP": "admission",
            "SHED": "shed", "SHEDNOCAP": "shednocap", "DVFS": "dvfs", "SHEDQD": "shed", "DVFSDROP": "dvfs"}

POWER_LOOP = r"""
while [ ! -e "$2" ]; do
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


GOVS = sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*/scaling_governor"))


def read_govs():
    return [open(g).read().strip() for g in GOVS]


def set_perf():
    for g in GOVS:
        subprocess.run(["sudo", "-n", "tee", g], input="performance", text=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    return read_govs()


class GovSampler(threading.Thread):
    """Logs governor(s), current frequency and ceiling once per second; records any deviation."""
    def __init__(self, path):
        super().__init__(daemon=True)
        self.path, self.stop, self.bad, self.rows = path, threading.Event(), [], []

    def run(self):
        with open(self.path, "w") as f:
            f.write("t_unix,governors,cur_khz,max_khz\n")
            while not self.stop.is_set():
                gv = read_govs(); cur = int(open(CURF).read()); mx = int(open(MAXF).read())
                f.write(f"{time.time():.3f},{'|'.join(gv)},{cur},{mx}\n"); f.flush()
                self.rows.append((gv, cur, mx))
                if any(x != "performance" for x in gv):
                    self.bad.append(f"governor {gv}")
                self.stop.wait(1.0)


def freq_ok(rows, arm):
    """Fixed-clock arm: every second at 2400 MHz. DVFSDROP: current frequency = ceiling within 50 MHz
    (at most 2% of seconds off)."""
    if not rows:
        return False, "no samples"
    if arm == "DVFSDROP":
        off = [r for r in rows if abs(r[1] - r[2]) > 50000]
    else:
        off = [r for r in rows if r[1] < 2400000 or r[2] < 2400000]
    # the DVFS loop moves the ceiling once per second and this sampler is asynchronous, so allow
    # up to 2% of seconds caught mid-change; the fixed-clock arm must hold 2400 MHz throughout
    allowed = int(0.02 * len(rows)) if arm == "DVFSDROP" else 0
    return (len(off) <= allowed), f"{len(off)} of {len(rows)} seconds off (allowed {allowed})"


def caps_from(calib):
    lo, hi = calib["idle_temp_c"], calib["soak_temp_c"]
    band = lambda f: round(lo + f * (hi - lo), 1)
    return {"primary": band(0.60), "tight": band(0.35)}


def rid(r):
    return f"{r['block']}_{r['mix']}_{r['cap_name']}_{r['load']}_{r['arm']}_r{r['rep']}"


def matrix(block, caps, arms_f):
    runs = []
    if block == "F":
        cells = (("tight", "med"), ("primary", "med"), ("primary", "high"))
        for (cap_name, load), arm, rep in itertools.product(cells, arms_f, (1, 2, 3, 4)):
            runs.append(dict(block="F", mix="hetero", arrival="poisson", load=load, arm=arm,
                             mode=arm, cap_name=cap_name, t_cap=caps[cap_name], rep=rep))
    elif block in ("H", "HR"):
        # Block H (addendum of 25 Dec 2026): DVFS with the SPLIT-DUTY+DROP deadline drop, with SHED as the
        # same-session comparator, in Block F cells (a) and (c)
        cells = (("tight", "med"), ("primary", "high"))
        for (cap_name, load), arm, rep in itertools.product(cells, ("DVFSDROP", "SHED"), (1, 2, 3, 4)):
            runs.append(dict(block=block, mix="hetero", arrival="poisson", load=load, arm=arm,
                             mode=arm, cap_name=cap_name, t_cap=caps[cap_name], rep=rep))
    elif block == "G":
        for load, arm, rep in itertools.product(("high", "extreme"), ("SHED", "SHEDQD"), (1, 2, 3)):
            runs.append(dict(block="G", mix="homo", arrival="poisson", load=load, arm=arm,
                             mode=arm, cap_name="primary", t_cap=caps["primary"], rep=rep))
    return runs


def order(runs, seed):
    out = []
    for rep in sorted({r["rep"] for r in runs}):
        these = [r for r in runs if r["rep"] == rep]
        random.Random(seed * 100 + rep).shuffle(these)
        out += these
    return out


def gate(calib, skip=False):
    if skip:
        return read_temp(), 0.0, True
    target = calib["idle_temp_c"] + GATE_ABOVE_IDLE
    t0 = time.time()
    while read_temp() > target and time.time() - t0 < GATE_MAX_S:
        time.sleep(5)
    return read_temp(), time.time() - t0, read_temp() <= target


def set_maxf(khz):
    subprocess.run(["sudo", "-n", "tee", MAXF], input=str(khz), text=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def dvfs_works():
    """Can the frequency ceiling be moved? Set 1.5 GHz, read back, restore 2.4 GHz."""
    try:
        set_maxf(1500000)
        time.sleep(1.0)
        cur = int(open(CURF).read())
        mx = int(open(MAXF).read())
    finally:
        set_maxf(2400000)
    ok = mx == 1500000 and cur <= 1500000
    return ok, f"max={mx} cur={cur}"


def execute(r, calib, logs, dur, skip_gate=False):
    d = f"{logs}/{rid(r)}"
    if os.path.exists(f"{d}/_DONE"):
        return "skip"
    os.makedirs(d, exist_ok=True)
    t_start, waited, gated = gate(calib, skip_gate)
    gov_before = set_perf()
    if any(g != "performance" for g in gov_before):
        open(f"{T3}/ABORT", "w").write(f"{rid(r)}: governor before run {gov_before}\n")
        return f"ABORT governor before run {gov_before}"
    models = HOMO if r["mix"] == "homo" else HETERO
    rates = {m: calib["models"][m]["solo_rate"] * LOAD_FRACS[r["load"]] for m in models}
    arm = r["arm"]
    cmode = ARM_MODE[arm]
    cfg = {**r, "run_id": rid(r), "duration": dur, "rates": rates, "models": models,
           "ctrl_mode": cmode, "harness": "external-generator (gen3f/tenant3f)",
           "start_temp_c": t_start, "gate_wait_s": round(waited, 1), "gate_ok": gated,
           "governor_before": gov_before, "cur_khz_before": int(open(CURF).read()),
           "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if arm == "SHEDNOCAP":
        cfg["nocap_rates"] = [round(NOCAP_FRAC * COLOC_CAP[m], 4) for m in models]
    json.dump(cfg, open(f"{d}/config.json", "w"), indent=1)

    shed_dir = f"{d}/shed" if cmode in ("shed", "shednocap") else None
    if shed_dir:
        os.makedirs(shed_dir, exist_ok=True)
    sampler = GovSampler(f"{d}/governor.csv")
    sampler.start()
    stop_power = f"{d}/.power_stop"
    power = subprocess.Popen(["bash", "-c", POWER_LOOP, "_", f"{d}/power.csv", stop_power],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    t0 = time.time() + 4.0
    procs = []
    for i, m in enumerate(models):
        out = f"{d}/latency_t{i}_{m}.csv"
        gen = subprocess.Popen([PY, f"{T3}/gen3f.py", "--rate", str(rates[m]), "--t0", f"{t0:.6f}",
                                "--duration", str(dur + 5), "--seed", str(100 * r["rep"] + i),
                                "--out", out], stdout=subprocess.PIPE)
        cmd = [PY, f"{T3}/tenant3f.py", "--model", MODELS[m], "--tenant-id", f"t{i}_{m}",
               "--t0", f"{t0:.6f}", "--duration", str(dur + 5), "--output", out]
        if shed_dir:
            cmd += ["--shed-rate-file", f"{shed_dir}/t{i}.rate"]
        if arm in ("SPLITDUTYDROP", "DVFSDROP"):
            cmd += ["--deadline-drop-ms", f"{(K_SLA - 1) * calib['models'][m]['solo_med_ms']:.3f}"]
        if arm == "SHEDQD":
            cmd += ["--qd-limit-ms", f"{K_SLA * calib['models'][m]['solo_med_ms']:.3f}"]
        ten = subprocess.Popen(cmd, stdin=gen.stdout, stdout=subprocess.DEVNULL,
                               stderr=open(f"{d}/tenant{i}.err", "w"))
        gen.stdout.close()
        subprocess.run(["sudo", "tee", f"{CG}/t{i}/cgroup.procs"], input=str(ten.pid), text=True,
                       stdout=subprocess.DEVNULL)
        procs.append((gen, ten))
    time.sleep(max(0.0, t0 - 1.0 - time.time()))
    ctrl = [PY, f"{T3}/controller3f.py", "--mode", cmode, "--calib", f"{T3}/calib.json",
            "--models", *models, "--t-cap", str(r["t_cap"]), "--duration", str(dur + 1),
            "--output", f"{d}/controller.csv"]
    if shed_dir:
        ctrl += ["--shed-dir", shed_dir]
    if arm == "SHEDNOCAP":
        ctrl += ["--nocap-rates", *[str(v) for v in cfg["nocap_rates"]]]
    try:
        c = subprocess.run(ctrl, capture_output=True, text=True)
        rc = c.returncode
        if rc != 0:
            open(f"{d}/controller.err", "w").write(c.stdout + c.stderr)
    finally:
        if cmode == "dvfs":
            set_maxf(2400000)
    for gen, ten in procs:
        for p in (ten, gen):
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.kill()
    open(stop_power, "w").close()
    time.sleep(0.5)
    try:
        os.killpg(power.pid, 15)
    except ProcessLookupError:
        pass
    sampler.stop.set(); sampler.join(timeout=5)
    gov_after = read_govs()
    # judge the clock over the controlled part of the run (tenant time >= 5 s, before the drain)
    rows = sampler.rows[5:dur]
    fok, fmsg = freq_ok(rows, arm)
    cfg.update({"governor_after": gov_after, "governor_deviations": sampler.bad[:20], "clock_check": fmsg})
    json.dump(cfg, open(f"{d}/config.json", "w"), indent=1)
    if sampler.bad or any(g != "performance" for g in gov_after) or not fok:
        open(f"{T3}/ABORT", "w").write(f"{rid(r)}: governor/clock check failed: {sampler.bad[:3]} after={gov_after} {fmsg}\n")
        return f"ABORT governor/clock check failed ({fmsg}; after={gov_after})"
    ok = rc == 0 and all(os.path.exists(f"{d}/latency_t{i}_{m}.csv") and
                         os.path.getsize(f"{d}/latency_t{i}_{m}.csv") > 200
                         for i, m in enumerate(models))
    if ok:
        open(f"{d}/_DONE", "w").write("ok\n")
    return f"{'ok' if ok else 'FAIL'} start={t_start:.1f}C wait={waited:.0f}s gate_ok={gated}"


def main():
    calib = json.load(open(f"{T3}/calib.json"))
    caps = caps_from(calib)
    for i in range(3):
        os.makedirs(f"{CG}/t{i}", exist_ok=True)
    if os.path.exists(f"{T3}/ABORT"):
        log("HR: ABORT file present, not starting")
        raise SystemExit(2)
    dv_ok, dv_msg = dvfs_works()
    log(f"HR preflight: frequency ceiling {'works' if dv_ok else 'DOES NOT WORK'} ({dv_msg}); governors {read_govs()}")
    if not dv_ok:
        open(f"{T3}/ABORT", "w").write("frequency ceiling does not work\n")
        raise SystemExit(2)
    os.makedirs(LOGS, exist_ok=True)
    runs = order(matrix("HR", caps, []), seed=13)
    log(f"HR: {len(runs)} runs, caps {caps}, arms {sorted({r['arm'] for r in runs})}")
    for k, r in enumerate(runs, 1):
        t0 = time.time()
        st = execute(r, calib, LOGS, DUR)
        log(f"HR [{k}/{len(runs)}] {rid(r)}: {st} ({time.time() - t0:.0f}s)")
        if st.startswith("ABORT"):
            log("HR: ABORTED")
            raise SystemExit(3)
        if not st.startswith("skip"):
            time.sleep(GAP)
    log("BLOCK HR DONE")


if __name__ == "__main__":
    main()
