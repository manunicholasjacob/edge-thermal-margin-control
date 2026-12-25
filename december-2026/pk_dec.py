#!/usr/bin/env python3
"""Closed-form M/G/1 estimate of tight-SLA goodput for the Block F arms without a quota or a drop rule.

Per tenant: arrival rate lambda = completions per second in [20, 180) s (the admitted stream for SHED),
service moments E[S], E[S^2] from the run's own logged service times, rho = lambda E[S].
Pollaczek-Khinchine: E[W] = lambda E[S^2] / (2 (1 - rho)). Waiting time approximated as P(W > t) =
rho exp(-rho t / E[W]) (an atom of 1 - rho at zero, exponential tail). A request meets the SLA when
W + S <= k s_solo, so goodput = lambda * mean over service samples of P(W <= k s_solo - S).
rho >= 1 gives zero. SPLIT-DUTY (quota phases) and SPLIT-DUTY+DROP (impatience) are not covered.
Usage: pk_dec.py <logs root> <all_results3w.json> <out.json>
"""
import csv, json, math, sys

import numpy as np

ROOT, RES, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
CAL = json.load(open(f"{ROOT}/calib.json"))
R = json.load(open(RES))
K = 2.5
out = {}
for rid, r in R.items():
    c = r["config"]
    if c["block"] != "F" or c["arm"] not in ("SHED", "DVFS", "UNCAPPED"):
        continue
    tot = 0.0
    for i, m in enumerate(c["models"]):
        rows = [x for x in csv.DictReader(open(f"{ROOT}/logs/{rid}/latency_t{i}_{m}.csv")) if 20 <= float(x["t_s"]) < 180]
        S = np.array([float(x["service_ms"]) / 1000 for x in rows])
        lam = len(S) / 160.0
        if len(S) == 0:
            continue
        ES, ES2 = S.mean(), (S ** 2).mean()
        rho = lam * ES
        if rho >= 1:
            continue
        EW = lam * ES2 / (2 * (1 - rho))
        d = K * CAL["models"][m]["solo_med_ms"] / 1000 - S
        p = np.where(d > 0, 1 - rho * np.exp(-rho * np.clip(d, 0, None) / max(EW, 1e-9)), 0.0)
        tot += lam * float(p.mean())
    out[rid] = tot
json.dump(out, open(OUT, "w"), indent=1)
print(len(out), "runs ->", OUT)
