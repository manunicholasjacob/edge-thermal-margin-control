#!/usr/bin/env python3
"""Queueing model of duty throttling versus shedding (Section "Model"), checked against the runs.

Per tenant, a FIFO single server fed by Poisson arrivals at the run's intended rate (fresh draws,
not the logged arrivals). Request work w is drawn from the measured service times of a reference
run of the same cell and replication in which the tenant had no CPU quota (the SHED run, or the run
itself for UNCAPPED and SHED-type arms), so co-location slowdown is an input, not a fitted value.
Enforcement is replayed from the run's own controller log, second by second:
  duty arms  CFS bandwidth control: quota q = x(t) * P per period P (100 ms unless the run used
             10 ms); a request runs until its work is done, the period ends (quota refills) or the
             period's quota is used up (the tenant then waits for the next period)
  shed arms  token bucket at the logged admitted rate a(t), burst max(a, 1), rejection at arrival
  DVFS       work stretched by 2400 / f(t) MHz (frequency ceiling from the log), no quota
  +DROP      a request that has waited more than (k - 1) solo medians at the head of the queue is dropped
Queue cap 500. Goodput = requests completed in [20, 180) s within k x solo median, per second.
No parameter is fitted to goodput. Output: model_dec.json {run_id: {tenant: predicted goodput}}.
Usage: model_dec.py <logs root (contains logs/ and calib.json)> <all_results3w.json> <out.json>
"""
import collections, csv, glob, json, math, os, sys

import numpy as np

ROOT, RES, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
CAL = json.load(open(f"{ROOT}/calib.json"))
R = json.load(open(RES))
K = 2.5
QCAP = 500


def ctrl_trace(d, n):
    rows = list(csv.DictReader(open(f"{d}/controller.csv")))
    duty = [[float(r[f"duty{i}"]) for r in rows] for i in range(n)]
    admit = [[float(r[f"admit{i}"]) for r in rows] for i in range(n)]
    fmax = [float(r["fmax_mhz"]) if "fmax_mhz" in r else 2400.0 for r in rows]
    return duty, admit, fmax


def service_samples(d, i, m):
    v = [float(r["service_ms"]) / 1000 for r in csv.DictReader(open(f"{d}/latency_t{i}_{m}.csv"))
         if r["warmup"] != "1"]
    return np.array(v)


def at(trace, t, offset=1.2):
    """Controller value in force at tenant time t (controller starts about 1.2 s after tenants)."""
    j = int(math.floor(t - offset))
    if j < 0:
        return None
    return trace[min(j, len(trace) - 1)]


def simulate(rate, work, solo, dur, mode, duty=None, admit=None, fmax=None, period=0.1,
             drop=False, seed=0):
    rng = np.random.default_rng(seed)
    T_end = dur + 5.0
    n_arr = rng.poisson(rate * T_end)
    arr = np.sort(rng.uniform(0, T_end, n_arr))
    w = rng.choice(work, size=n_arr)
    deadline = K * solo
    met = 0
    t_free = 0.0           # server free at
    per_idx, used = -1, 0.0
    tokens, last = 1.0, 0.0
    queue_end = collections.deque()  # completion times of admitted requests still in system (for the cap)
    lost = 0
    for a, wk in zip(arr, w):
        if mode == "shed":
            r = at(admit, a)
            if r is not None:
                tokens = min(max(r, 1.0), tokens + r * (a - last))
                last = a
                if tokens < 1.0:
                    lost += 1
                    continue
                tokens -= 1.0
            else:
                last = a
        while queue_end and queue_end[0] <= a:
            queue_end.popleft()
        if len(queue_end) >= QCAP:
            lost += 1
            continue
        t = max(a, t_free)
        if drop and (t - a) > (K - 1) * solo:
            lost += 1
            continue
        if mode == "duty":
            rem = wk
            while rem > 1e-9:
                p = math.floor(t / period + 1e-9)
                if p != per_idx:
                    per_idx, used = p, 0.0
                x = at(duty, t)
                q = (x if x is not None else 1.0) * period
                if x is not None and x >= 0.999:
                    q = period
                e = (p + 1) * period
                c = min(rem, e - t, max(q - used, 0.0))
                t += c
                rem -= c
                used += c
                if rem <= 1e-9:
                    break
                if t >= e - 1e-12 or used >= q - 1e-12:
                    t = e + 1e-9
        elif mode == "dvfs":
            f = at(fmax, t)
            t += wk * 2400.0 / (f if f else 2400.0)
        else:
            t += wk
        t_free = t
        queue_end.append(t)
        if 20.0 <= t < dur and (t - a) <= deadline:
            met += 1
    return met / (dur - 20.0)


def ref_dir(cfg, root):
    """Run whose tenants had no quota in the same cell and replication: SHED if it exists."""
    b = cfg["block"]
    if b in ("E3", "E6", "E8"):
        cand = cfg["run_id"].replace(f"_{cfg['mode']}_", "_shed_")
    elif b in ("F",):
        cand = cfg["run_id"].replace(f"_{cfg['arm']}_", "_SHED_")
    elif b == "G":
        cand = cfg["run_id"].replace(f"_{cfg['arm']}_", "_SHED_")
    else:
        return None
    d = f"{root}/logs/{cand}"
    return d if os.path.exists(f"{d}/_DONE") else None


def main():
    out = {}
    for rid, r in sorted(R.items()):
        cfg = r["config"]
        if cfg["block"] not in ("E3", "E6", "E8", "F", "G"):
            continue
        d = f"{ROOT}/logs/{rid}"
        ref = ref_dir(cfg, ROOT)
        if ref is None:
            continue
        models = cfg["models"]
        n = len(models)
        duty, admit, fmax = ctrl_trace(d, n)
        arm = cfg.get("arm") or cfg["mode"]
        mode = {"admission": "duty", "SPLITDUTY": "duty", "SPLITDUTYDROP": "duty", "shed": "shed",
                "SHED": "shed", "SHEDNOCAP": "shed", "SHEDQD": "shed", "equal": "free",
                "UNCAPPED": "free", "DVFS": "dvfs"}[arm]
        if arm == "SHEDQD":
            continue      # delay-based admission is not modelled
        res = {}
        for i, m in enumerate(models):
            solo = CAL["models"][m]["solo_med_ms"] / 1000
            own = mode in ("free", "shed")
            work = service_samples(d if own else ref, i, m)
            if mode == "dvfs":
                # DVFS admits the whole stream, so its unthrottled reference is the same-seed UNCAPPED run
                # (the SHED run sheds a quarter of arrivals and understates co-located interference)
                unc = ref.replace("_SHED_", "_UNCAPPED_")
                work = service_samples(unc if os.path.exists(f"{unc}/_DONE") else ref, i, m)
            g = simulate(cfg["rates"][m], work, solo, cfg["duration"], mode, duty=duty[i],
                         admit=admit[i], fmax=fmax, period=cfg.get("period", 100000) / 1e6,
                         drop=(arm == "SPLITDUTYDROP"), seed=1000 * cfg["rep"] + i)
            res[f"t{i}_{m}"] = g
        res["total"] = sum(res.values())
        out[rid] = res
    json.dump(out, open(OUT, "w"), indent=1)
    print(len(out), "runs modelled ->", OUT)
    # Block H after the runs: DVFS+DROP with its own frequency-ceiling trace (keys unc, shed) and with its
    # logged clock (keys unc_clock, shed_clock), work from the same-seed Block F UNCAPPED run (the
    # registered reference) and from the same-session, same-seed SHED run
    outh = {}
    for rid, r in sorted(R.items()):
        cfg = r["config"]
        if cfg["block"] != "H" or cfg["arm"] != "DVFSDROP":
            continue
        d = f"{ROOT}/logs/{rid}"
        models = cfg["models"]
        _, _, fmax = ctrl_trace(d, len(models))
        # the logged clock: differs from the ceiling in Block H, which ran with a load-following governor
        clock = [float(x["freq_mhz"]) for x in csv.DictReader(open(f"{d}/controller.csv"))]
        refs = {"unc": f"{ROOT}/logs/" + rid.replace("H_", "F_", 1).replace("_DVFSDROP_", "_UNCAPPED_"),
                "shed": f"{ROOT}/logs/" + rid.replace("_DVFSDROP_", "_SHED_")}
        res = {}
        for key, ref in refs.items():
            if not os.path.exists(f"{ref}/_DONE"):
                continue
            for suffix, trace in (("", fmax), ("_clock", clock)):
                tot = 0.0
                for i, m in enumerate(models):
                    solo = CAL["models"][m]["solo_med_ms"] / 1000
                    tot += simulate(cfg["rates"][m], service_samples(ref, i, m), solo, cfg["duration"], "dvfs",
                                    fmax=trace, drop=True, seed=1000 * cfg["rep"] + i)
                res[key + suffix] = tot
        outh[rid] = res
    if outh:
        oh = OUT[:-5] + "_H.json" if OUT.endswith(".json") else OUT + "_H"
        json.dump(outh, open(oh, "w"), indent=1)
        print(len(outh), "Block H runs re-modelled ->", oh)


if __name__ == "__main__":
    main()
