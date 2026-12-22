#!/usr/bin/env python3
"""Aggregate the December 2026 campaign (thermal3) into all_results3.json.

Same per-tenant metrics as analyze2.py (tight SLA = 2.5x solo median service time,
loose = 6x; warmup rows dropped), plus what E1 to E3 need:
  - shed and arrived counts from the tenant .meta files; a shed or dropped request
    counts as a violated request, and served-only p99 is reported separately
  - the controller budget: seed (first tick) and median after t = 60 s
  - start-temperature gate outcome from config.json
  - PMIC power (E3): mean rail power during the run, energy per served request
Usage: analyze3.py [--root ~/thermal3]   (works on a pulled copy too)
"""
import argparse, csv, glob, json, os

import numpy as np

SLA = {"tight": 2.5, "loose": 6.0}


def meta(path):
    out = {"dropped": 0, "shed": 0, "arrived": None}
    if os.path.exists(path):
        for line in open(path):
            k, _, v = line.strip().partition("=")
            if k in out:
                out[k] = int(v)
    return out


def tenant(path, solo_med, dur):
    lat = [float(r["latency_ms"]) for r in csv.DictReader(open(path)) if r["warmup"] != "1"]
    lat = np.array(lat)
    m = meta(path + ".meta")
    span = dur - 20.0
    o = {"n": int(len(lat)), **m,
         "p50_ms": float(np.percentile(lat, 50)) if len(lat) else None,
         "p99_ms": float(np.percentile(lat, 99)) if len(lat) else None,
         "throughput": len(lat) / span}
    lost = m["dropped"] + m["shed"]
    for name, k in SLA.items():
        met = int((lat <= k * solo_med).sum()) if len(lat) else 0
        o[f"goodput_{name}"] = met / span
        o[f"viol_{name}"] = 1.0 - met / max(len(lat) + lost, 1)
    if m["arrived"]:
        o["shed_frac"] = m["shed"] / m["arrived"]
    return o


def controller(path, t_cap):
    rows = list(csv.DictReader(open(path)))
    after = [r for r in rows if float(r["t_s"]) >= 20]
    T = np.array([float(r["T_c"]) for r in after])
    late = [float(r["budget"]) for r in rows if float(r["t_s"]) >= 60]
    return {"T_mean": float(T.mean()), "T_max": float(T.max()),
            "cap_exceed_frac": float((T > t_cap + 0.5).mean()),
            "T_over_cap_mean": float(np.clip(T - t_cap, 0, None).mean()),
            "agg_duty_mean": float(np.mean([float(r["agg_duty"]) for r in after])),
            "budget_seed": float(rows[0]["budget"]),
            "budget_late_median": float(np.median(late)) if late else None,
            "solver_ms_mean": float(np.mean([float(r["solver_ms"]) for r in after]))}


def power(path, t0_hint=None):
    if not os.path.exists(path):
        return None
    w = []
    for line in open(path):
        try:
            w.append(float(line.strip().split(",")[1]))
        except (IndexError, ValueError):
            pass
    return float(np.mean(w[100:])) if len(w) > 150 else None  # skip ~10 s warmup


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/thermal3"))
    a = ap.parse_args()
    calib = json.load(open(f"{a.root}/calib.json"))
    res = {}
    for d in sorted(glob.glob(f"{a.root}/logs/*/")):
        if not os.path.exists(f"{d}/_DONE"):
            continue
        cfg = json.load(open(f"{d}/config.json"))
        r = {"config": cfg, "tenants": {}}
        for i, m in enumerate(cfg["models"]):
            r["tenants"][f"t{i}_{m}"] = tenant(f"{d}/latency_t{i}_{m}.csv",
                                               calib["models"][m]["solo_med_ms"], cfg["duration"])
        r["controller"] = controller(f"{d}/controller.csv", cfg["t_cap"])
        ts = list(r["tenants"].values())
        for name in SLA:
            r[f"goodput_{name}"] = sum(t[f"goodput_{name}"] for t in ts)
            r[f"viol_{name}"] = float(np.mean([t[f"viol_{name}"] for t in ts]))
        r["p99_worst_ms"] = max(t["p99_ms"] or 0 for t in ts)
        r["throughput"] = sum(t["throughput"] for t in ts)
        r["shed_frac"] = (sum(t["shed"] for t in ts) / sum(t["arrived"] for t in ts)
                          if all(t["arrived"] for t in ts) else None)
        pw = power(f"{d}/power.csv")
        if pw is not None:
            r["power_w"] = pw
            served = sum(t["n"] for t in ts)
            r["energy_per_served_j"] = pw * (cfg["duration"] - 20) / max(served, 1)
        res[os.path.basename(d.rstrip("/"))] = r
    out = f"{a.root}/all_results3.json"
    json.dump(res, open(out, "w"), indent=1)
    print(f"{len(res)} runs -> {out}")


if __name__ == "__main__":
    main()
