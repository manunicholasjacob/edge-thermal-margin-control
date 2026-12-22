#!/usr/bin/env python3
"""Pre-registered profile rule and predictions for E1 (written 22 Dec 2026, before any E1 run).

Why the profiles are chosen by rule. Whether the thermal cap binds depends on the
equilibrium duty budget X* that integral feedback settles at, and that moves with the
room. So the rule is fixed now and applied to the X* measured on the Pi just before
E1 (probe block P at the tight cap, E3's admission runs at high and extreme load at
the primary cap: median budget after t = 60 s, over those runs).

The rule (per cap, with X = X*):
  - Each tenant i gets a load fraction d_i in {0.05, 0.10, ..., 0.95} of its solo rate,
    so its arrival rate is lambda_i = d_i * solo_rate_i and, with proportional duty
    curves, it needs duty d_i / RHO to run at utilization RHO = 0.8.
  - Binding: sum(d_i) >= 1.07 * X (aggregate demand above the budget, so the cap binds).
  - Predicted tight-SLA goodput of an allocation: a tenant counts its lambda_i if its
    utilization d_i / x_i <= 0.85, else 0 (overloaded queues blow through the SLA).
  - CONVEX with the demand utility allocates water-filling style: x_i = min(need_i, w)
    with sum = X. MATCHED and ADMISSION split equally: x_i = X / 3. EQUAL (no caps)
    gives everyone what it asks for but is not held to the cap.
  - Profile A = the binding profile that maximizes predicted goodput(CONVEX) minus
    goodput(ADMISSION); ties go to the larger total demand, then lexicographic order.
  - Profile B = the same search restricted to a different model in the heaviest role
    than profile A (tests that the effect is not tied to one model).
Pre-registered expectation: in both profiles and at both caps CONVEX beats MATCHED and
ADMISSION on tight-SLA goodput by more than the spread of the MATCHED replications, and
MATCHED ties ADMISSION (same aggregate, same equal split). If CONVEX does not beat
MATCHED where this file predicts it should, that is the reported result.
"""
import argparse, csv, glob, hashlib, itertools, json, os, statistics, time

T3 = os.path.expanduser("~/thermal3")
MODELS = ["mnv2", "resnet18", "squeezenet"]
RHO = 0.8
RHO_OK = 0.85
BIND = 1.07
GRID = [round(0.05 * k, 2) for k in range(1, 20)]


def water_fill(need, budget):
    n = len(need)
    order = sorted(range(n), key=lambda i: need[i])
    x = [0.0] * n
    left, k = budget, n
    for idx in order:
        share = left / k
        x[idx] = min(need[idx], share, 1.0)
        left -= x[idx]
        k -= 1
    return x


def goodput(d, x, solo):
    return sum(d[i] * solo[i] for i in range(3) if x[i] > 0 and d[i] / x[i] <= RHO_OK)


def evaluate(d, X, solo):
    need = [min(1.0, di / RHO) for di in d]
    xc = water_fill(need, X)
    xe = [X / 3] * 3
    return {"convex_x": xc, "equal_split_x": xe,
            "pred_goodput_convex": goodput(d, xc, solo),
            "pred_goodput_equal_split": goodput(d, xe, solo),
            "pred_goodput_uncapped": sum(d[i] * solo[i] for i in range(3)
                                         if d[i] <= RHO_OK)}


def choose(X, solo, exclude_heavy=None):
    best = None
    for d in itertools.product(GRID, repeat=3):
        if sum(d) < BIND * X:
            continue
        heavy = MODELS[max(range(3), key=lambda i: d[i])]
        if exclude_heavy and heavy == exclude_heavy:
            continue
        e = evaluate(d, X, solo)
        gap = e["pred_goodput_convex"] - e["pred_goodput_equal_split"]
        key = (round(gap, 6), sum(d), [-v for v in d])
        if best is None or key > best[0]:
            best = (key, d, e, heavy)
    _, d, e, heavy = best
    return {"fracs": dict(zip(MODELS, d)), "heavy": heavy,
            "pred_gap": e["pred_goodput_convex"] - e["pred_goodput_equal_split"], **e}


def measured_budget(pattern):
    vals = []
    for f in glob.glob(f"{T3}/logs/{pattern}/controller.csv"):
        rows = [r for r in csv.DictReader(open(f)) if float(r["t_s"]) >= 60]
        if rows:
            vals.append(statistics.median(float(r["budget"]) for r in rows))
    return (statistics.median(vals), vals) if vals else (None, [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--x-primary", type=float)
    ap.add_argument("--x-tight", type=float)
    args = ap.parse_args()
    calib = json.load(open(f"{T3}/calib.json"))
    solo = [calib["models"][m]["solo_rate"] for m in MODELS]
    xp, vp = (args.x_primary, []) if args.x_primary else measured_budget(
        "E3_hetero_poisson_*_admission_r*")
    xt, vt = (args.x_tight, []) if args.x_tight else measured_budget(
        "P_hetero_poisson_high_admission_tight_r*")
    # E3 admission includes med load, which may not bind: keep only binding runs
    if not args.x_primary:
        vp_b = []
        for f in glob.glob(f"{T3}/logs/E3_hetero_poisson_*_admission_r*/controller.csv"):
            if "_med_" in f:
                continue
            rows = [r for r in csv.DictReader(open(f)) if float(r["t_s"]) >= 60]
            vp_b.append(statistics.median(float(r["budget"]) for r in rows))
        xp, vp = statistics.median(vp_b), vp_b
    out = {"written": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "rule_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
           "X_star": {"primary": xp, "tight": xt},
           "X_star_runs": {"primary": vp, "tight": vt},
           "profiles": {}}
    for cap, X in (("primary", xp), ("tight", xt)):
        a = choose(X, solo)
        b = choose(X, solo, exclude_heavy=a["heavy"])
        out["profiles"][cap] = {"A": a, "B": b}
    txt = json.dumps(out, indent=1)
    print(txt)
    if args.write:
        open(f"{T3}/e1_profiles.json", "w").write(txt)


if __name__ == "__main__":
    main()
