#!/usr/bin/env python3
"""Thermal-margin controller, December 2026 extension (E1 to E3).

Adds to controller2.py, which it otherwise reproduces:
  --utility demand   CONVEX caps each tenant's utility at its arrival rate,
                     mu_i(x) = min(envelope_i(x), lambda_i). With unequal demand
                     the proportional-fair optimum is no longer an equal split (E1).
  --ki, --seed-factor  integral gain and a multiplier on the law-derived seed
                     budget, so feedback can be switched off and the seed moved (E2).
  --mode shed        no cpu.max quota; the same law-plus-feedback budget X is turned
                     into a per-tenant admitted request rate mu_i(X/n), written to
                     <shed-dir>/t<i>.rate for the tenant's token bucket (E3).
Every tick logs the budget so the analysis can see what feedback did.
"""
import argparse, csv, json, os, signal, time

import numpy as np
import psutil

THERMAL = "/sys/class/thermal/thermal_zone0/temp"
FREQ = "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"
CG = "/sys/fs/cgroup/thermal2"


def read_temp():
    return int(open(THERMAL).read()) / 1000.0


def read_freq():
    return int(open(FREQ).read()) / 1000.0


PERIOD_US = [100000]


def set_duty(idx, duty):
    per = PERIOD_US[0]
    quota = "max" if duty >= 0.999 else str(max(int(duty * per), max(1000, per // 20)))
    with open(f"{CG}/t{idx}/cpu.max", "w") as f:
        f.write(f"{quota} {per}")


def concave_mu(curve):
    pts = sorted(curve)
    segs = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        a = (y2 - y1) / (x2 - x1)
        segs.append((a, y1 - a * x1))
    return segs


def mu_at(segs, x):
    return min(a * x + b for a, b in segs)


def solve_convex(segs_per_tenant, x_budget, n, caps=None, floor=0.05):
    import cvxpy as cp
    x = cp.Variable(n)
    mus = []
    for i, segs in enumerate(segs_per_tenant):
        exprs = [a * x[i] + b for a, b in segs]
        if caps is not None:
            exprs.append(cp.Constant(caps[i]))
        mus.append(cp.minimum(*exprs) if len(exprs) > 1 else exprs[0])
    obj = cp.Maximize(cp.sum([cp.log(m + 1e-3) for m in mus]) / n)
    floor = floor if floor * n <= x_budget else 0.05   # infeasible floor: fall back
    cons = [x >= floor, x <= 1.0, cp.sum(x) <= x_budget]
    prob = cp.Problem(obj, cons)
    try:
        prob.solve()
    except Exception:
        try:
            prob.solve(solver=cp.SCS)
        except Exception:
            pass
    if x.value is None or prob.status not in ("optimal", "optimal_inaccurate"):
        return [min(1.0, x_budget / n)] * n
    xs = [float(np.clip(v, 0.05, 1.0)) for v in x.value]
    if caps is not None:
        # past its demand a capped tenant's utility is flat, so the optimum is not
        # unique there and the solver may park spare budget anywhere. Keep the
        # solver's allocation up to each tenant's need, then spread any leftover
        # equally (up to 1 core each), so the duty trace is deterministic.
        need = [max(floor, duty_for_rate(segs_per_tenant[i], caps[i])) for i in range(n)]
        xs = [min(v, need[i]) for i, v in enumerate(xs)]
        left = x_budget - sum(xs)
        if left > 1e-6:
            room = [1.0 - v for v in xs]
            xs = [v + min(room[i], left / n) for i, v in enumerate(xs)]
        xs = [float(np.clip(v, 0.05, 1.0)) for v in xs]
    return xs


def duty_for_rate(segs, rate):
    """Smallest duty in [0.05, 1] whose envelope rate reaches `rate`."""
    lo, hi = 0.05, 1.0
    if mu_at(segs, hi) <= rate:
        return hi
    for _ in range(40):
        mid = (lo + hi) / 2
        if mu_at(segs, mid) >= rate:
            hi = mid
        else:
            lo = mid
    return hi


def water_fill(need, budget):
    """Max-min fair duties: every tenant gets min(need_i, level), level chosen so
    the total equals the budget; any surplus past all needs is spread equally."""
    n = len(need)
    need = [max(0.05, min(1.0, v)) for v in need]
    order = sorted(range(n), key=lambda i: need[i])
    x = [0.0] * n
    left, k = budget, n
    for idx in order:
        share = left / k
        x[idx] = need[idx] if need[idx] <= share else share
        left -= x[idx]
        k -= 1
    if left > 1e-9:  # budget above total need: spread the surplus
        for i in range(n):
            x[i] = min(1.0, x[i] + left / n)
    return [float(np.clip(v, 0.05, 1.0)) for v in x]


def write_rate(path, r):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(f"{r:.4f}\n")
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["convex", "admission", "matched", "quota", "equal", "shed", "shedconvex"],
                    required=True)
    ap.add_argument("--calib", default=os.path.expanduser("~/thermal3/calib.json"))
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--t-cap", type=float, default=60.0)
    ap.add_argument("--duration", type=float, default=180.0)
    ap.add_argument("--replay")
    ap.add_argument("--utility", choices=["log", "demand"], default="log")
    ap.add_argument("--demand", nargs="+", type=float,
                    help="per-tenant arrival rates (req/s) for --utility demand")
    ap.add_argument("--ki", type=float, default=0.05)
    ap.add_argument("--seed-factor", type=float, default=1.0)
    ap.add_argument("--shed-dir")
    ap.add_argument("--duty-floor", type=float, default=0.05,
                    help="E9: minimum per-tenant duty for CONVEX (latency SLA needs duty >= 1/k)")
    ap.add_argument("--period-us", type=int, default=100000,
                    help="cgroup cpu.max period (E4 tests 10000 against the default 100000)")
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    PERIOD_US[0] = args.period_us

    calib = json.load(open(args.calib))
    b0 = calib["idle_temp_c"]
    slope = calib["slope_c_per_pct"]
    u_bg = calib.get("bg_util_pct", 3.0)
    n = len(args.models)
    segs = [concave_mu(calib["models"][m]["duty_curve"]) for m in args.models]
    caps = args.demand if args.utility == "demand" else None
    if caps is not None and len(caps) != n:
        raise SystemExit("--demand needs one rate per tenant")

    u_max = max((args.t_cap - b0) / slope - u_bg, 5.0)
    x_seed = min(max(u_max / 25.0, n * 0.05), float(n))
    x_budget = float(np.clip(x_seed * args.seed_factor, n * 0.05, float(n)))

    replay = None
    if args.mode == "matched":
        rows = list(csv.DictReader(open(args.replay)))
        replay = [float(r["agg_duty"]) for r in rows]
    if args.mode in ("shed", "shedconvex"):
        os.makedirs(args.shed_dir, exist_ok=True)

    running = [True]
    signal.signal(signal.SIGTERM, lambda *_: running.__setitem__(0, False))
    signal.signal(signal.SIGINT, lambda *_: running.__setitem__(0, False))
    psutil.cpu_percent(interval=None)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    t0 = time.time()
    step = 0
    with open(args.output, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["step", "t_s", "T_c", "T_pred_c", "freq_mhz", "util_pct",
                    "solver_ms", "mode", "agg_duty", "budget"]
                   + [f"duty{i}" for i in range(n)] + [f"admit{i}" for i in range(n)])
        while running[0] and time.time() - t0 < args.duration:
            tick = time.time()
            T = read_temp()
            util = psutil.cpu_percent(interval=None)
            s0 = time.perf_counter()
            if args.mode in ("convex", "admission", "shed", "shedconvex") and step > 0:
                x_budget = float(np.clip(x_budget + args.ki * (args.t_cap - T),
                                         n * 0.05, float(n)))
            admit = [float("nan")] * n
            if args.mode == "convex":
                duties = solve_convex(segs, x_budget, n, caps, args.duty_floor)
            elif args.mode == "admission":
                duties = [min(1.0, x_budget / n)] * n
            elif args.mode == "matched":
                agg = replay[min(step, len(replay) - 1)]
                duties = [float(np.clip(agg / n, 0.05, 1.0))] * n
            elif args.mode == "quota":
                duties = [0.6] * n
            elif args.mode == "shed":
                duties = [1.0] * n  # no quota: the request gate does the throttling
                share = min(1.0, x_budget / n)
                admit = [mu_at(s, share) for s in segs]
                for i in range(n):
                    write_rate(f"{args.shed_dir}/t{i}.rate", admit[i])
            elif args.mode == "shedconvex":
                # E7: the convex (demand-utility) split decides per-tenant shares of the budget,
                # but they are enforced as admitted request rates, not cpu.max quotas
                duties = [1.0] * n
                shares = solve_convex(segs, x_budget, n, caps)
                admit = [mu_at(segs[i], shares[i]) for i in range(n)]
                for i in range(n):
                    write_rate(f"{args.shed_dir}/t{i}.rate", admit[i])
            else:
                duties = [1.0] * n
            solver_ms = (time.perf_counter() - s0) * 1000
            for i, d in enumerate(duties):
                set_duty(i, d)
            agg = x_budget if args.mode in ("shed", "shedconvex") else sum(duties)
            t_pred = b0 + slope * (25.0 * agg + u_bg)
            w.writerow([step, f"{tick - t0:.2f}", f"{T:.2f}", f"{t_pred:.2f}",
                        f"{read_freq():.0f}", f"{util:.1f}", f"{solver_ms:.2f}",
                        args.mode, f"{agg:.4f}", f"{x_budget:.4f}"]
                       + [f"{d:.4f}" for d in duties] + [f"{a:.4f}" for a in admit])
            f.flush()
            step += 1
            time.sleep(max(0.0, 1.0 - (time.time() - tick)))

    for i in range(n):
        set_duty(i, 1.0)


if __name__ == "__main__":
    main()
