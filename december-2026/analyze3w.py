#!/usr/bin/env python3
"""Windowed re-analysis of the December 2026 campaign (E1 to E9, F, G): all_results3w.json.

Same per-run schema as analyze3.py, with three differences:
  1. Window. Tenants run for duration + 5 s after their own start, the controller for the
     duration. Rates here count only requests completed between 20 s and 20 s + (duration - 20)
     after tenant start (for 180 s runs, [20, 180) s), divided by duration - 20 s. analyze3.py
     counted completions over [20, duration + 5) s and divided by duration - 20 s, which reads
     rates about 3% high and includes the last seconds after the controller had exited.
  2. Extra per-tenant fields: median and p99 service time and the stretch (median service
     time over the solo median), realized arrival rate over the whole tenant run against the
     intended rate, goodput at SLA multipliers k in K_GRID, served-only p99.
  3. Extra per-run fields: first-tick temperature, p95 of (T - cap), degree-seconds above the
     cap per 100 s, fan and RP1 statistics where logged (Block F/G), mean frequency ceiling,
     generator lateness and receive lag (Block F/G), energy per completed and per SLA-met request.
Lost requests (shed, dropped, expired) are counted over the whole run; the windowed violation
rate scales them by window / tenant run length.
Usage: analyze3w.py [--root ~/thermal3] [--out PATH]
"""
import argparse, csv, glob, json, os

import numpy as np

SLA = {"tight": 2.5, "loose": 6.0}
K_GRID = [1.5, 2.0, 2.5, 3.0, 4.0, 6.0, 8.0, 10.0]


def kv(path):
    out = {}
    if os.path.exists(path):
        for line in open(path):
            k, _, v = line.strip().partition("=")
            try:
                out[k] = float(v)
            except ValueError:
                pass
    return out


LEGACY = [False]
START = [20.0]     # --start: first second of the window (sensitivity check with 60)   # --legacy: analyze3.py's window ([20, dur+5) s, divided by dur-20) for the robustness check


def tenant(path, solo_med, dur, rate_intended):
    rows = list(csv.DictReader(open(path)))
    lo, hi = START[0], float(dur)
    if LEGACY[0]:
        hi = float(dur) + 5.0
    win = [r for r in rows if lo <= float(r["t_s"]) < hi]
    w180 = [float(r["latency_ms"]) for r in rows if START[0] <= float(r["t_s"]) < 180.0]   # follows --start
    lat = np.array([float(r["latency_ms"]) for r in win])
    svc = np.array([float(r["service_ms"]) for r in win])
    m = kv(path + ".meta")
    g = kv(path + ".gen")
    span = float(dur) - lo
    run_len = dur + 5.0
    arrived = m.get("arrived")
    lost = m.get("dropped", 0) + m.get("shed", 0)
    o = {"n": int(len(lat)), "dropped": int(m.get("dropped", 0)), "shed": int(m.get("shed", 0)),
         "arrived": int(arrived) if arrived is not None else None,
         "expired": int(m.get("expired", 0)), "overflow": int(m.get("overflow", m.get("dropped", 0))),
         "p50_ms": float(np.percentile(lat, 50)) if len(lat) else None,
         "p99_ms": float(np.percentile(lat, 99)) if len(lat) else None,
         "p99_180_ms": float(np.percentile(w180, 99)) if len(w180) else None,
         "svc_med_ms": float(np.median(svc)) if len(svc) else None,
         "svc_mean_ms": float(np.mean(svc)) if len(svc) else None,
         "svc_p99_ms": float(np.percentile(svc, 99)) if len(svc) else None,
         "stretch": float(np.median(svc) / solo_med) if len(svc) else None,
         "throughput": len(lat) / span,
         "rate_intended": rate_intended,
         "arr_rate": (arrived / run_len) if arrived else None}
    if arrived:
        o["arr_ratio"] = o["arr_rate"] / rate_intended if rate_intended else None
        o["shed_frac"] = m.get("shed", 0) / arrived
        o["lost_frac"] = lost / arrived
    lost_win = lost * span / run_len
    for name, k in SLA.items():
        met = int((lat <= k * solo_med).sum()) if len(lat) else 0
        o[f"goodput_{name}"] = met / span
        o[f"viol_{name}"] = 1.0 - met / max(len(lat) + lost_win, 1)
    last = [float(r["latency_ms"]) for r in rows if float(dur) - 40.0 <= float(r["t_s"]) < float(dur)]
    o["goodput_last40"] = sum(1 for x in last if x <= SLA["tight"] * solo_med) / 40.0
    o["goodput_k"] = {str(k): (int((lat <= k * solo_med).sum()) / span if len(lat) else 0.0) for k in K_GRID}
    for key in ("recv_lag_ms_mean", "recv_lag_ms_p99"):
        if key in m:
            o[key] = m[key]
    for key in ("late_ms_mean", "late_ms_p99", "late_ms_max", "scheduled"):
        if key in g:
            o[f"gen_{key}"] = g[key]
    return o


def controller(path, t_cap):
    rows = list(csv.DictReader(open(path)))
    after = [r for r in rows if float(r["t_s"]) >= START[0]]     # temperature fields follow --start
    T = np.array([float(r["T_c"]) for r in after])
    late = [float(r["budget"]) for r in rows if float(r["t_s"]) >= 60]
    o = {"T_mean": float(T.mean()), "T_max": float(T.max()),
         "T_first": float(rows[0]["T_c"]),
         "cap_exceed_frac": float((T > t_cap + 0.5).mean()),
         "cap_above_frac": float((T > t_cap).mean()),
         "T_over_cap_mean": float(np.clip(T - t_cap, 0, None).mean()),
         "T_minus_cap_p95": float(np.percentile(T - t_cap, 95)),
         "deg_s_over_per100s": float(np.clip(T - t_cap, 0, None).sum() * 100.0 / max(len(T), 1)),
         "agg_duty_mean": float(np.mean([float(r["agg_duty"]) for r in after])),
         "util_mean": float(np.mean([float(r["util_pct"]) for r in after])),
         "budget_seed": float(rows[0]["budget"]),
         "budget_late_median": float(np.median(late)) if late else None,
         "solver_ms_mean": float(np.mean([float(r["solver_ms"]) for r in after]))}
    lt = [r for r in rows if float(r["t_s"]) >= 60]
    k = 0
    while lt and f"duty{k}" in lt[0]:
        o.setdefault("duty_late_median", []).append(float(np.median([float(r[f"duty{k}"]) for r in lt])))
        k += 1
    if after and "fan_rpm" in after[0]:
        rpm = np.array([float(r["fan_rpm"]) for r in after])
        st = np.array([float(r["fan_state"]) for r in after])
        o.update({"fan_rpm_mean": float(rpm.mean()), "fan_state_mean": float(st.mean()),
                  "fan_state_max": float(st.max()),
                  "fan_on_frac": float((st >= 1).mean()),
                  "rp1_c_mean": float(np.mean([float(r["rp1_c"]) for r in after])),
                  "fmax_mhz_mean": float(np.mean([float(r["fmax_mhz"]) for r in after]))})
    if after:
        o["freq_mhz_mean"] = float(np.mean([float(r["freq_mhz"]) for r in after]))
    return o


def power(path):
    if not os.path.exists(path):
        return None
    w = []
    for line in open(path):
        try:
            w.append(float(line.strip().split(",")[1]))
        except (IndexError, ValueError):
            pass
    return float(np.mean(w[100:])) if len(w) > 150 else None   # skips 100 samples, about 13 s at the logged 7.5 Hz


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/thermal3"))
    ap.add_argument("--out")
    ap.add_argument("--legacy", action="store_true")
    ap.add_argument("--start", type=float, default=20.0)
    a = ap.parse_args()
    LEGACY[0] = a.legacy
    START[0] = a.start
    calib = json.load(open(f"{a.root}/calib.json"))
    res = {}
    for d in sorted(glob.glob(f"{a.root}/logs/*/")):
        if not os.path.exists(f"{d}/_DONE") or os.path.islink(d.rstrip("/\\")):
            continue   # symlinked aliases (E9 replay-path fix) are not separate runs
        cfg = json.load(open(f"{d}/config.json"))
        dur = cfg["duration"]
        r = {"config": cfg, "tenants": {}}
        for i, m in enumerate(cfg["models"]):
            r["tenants"][f"t{i}_{m}"] = tenant(f"{d}/latency_t{i}_{m}.csv", calib["models"][m]["solo_med_ms"],
                                               dur, cfg["rates"][m])
        r["controller"] = controller(f"{d}/controller.csv", cfg["t_cap"])
        ts = list(r["tenants"].values())
        for name in SLA:
            r[f"goodput_{name}"] = sum(t[f"goodput_{name}"] for t in ts)
            r[f"viol_{name}"] = float(np.mean([t[f"viol_{name}"] for t in ts]))
        r["goodput_k"] = {k: sum(t["goodput_k"][k] for t in ts) for k in ts[0]["goodput_k"]}
        r["goodput_last40"] = sum(t["goodput_last40"] for t in ts)
        r["p99_worst_ms"] = max(t["p99_ms"] or 0 for t in ts)
        r["p99_180_worst_ms"] = max(t["p99_180_ms"] or 0 for t in ts)
        r["throughput"] = sum(t["throughput"] for t in ts)
        r["offered"] = sum(cfg["rates"].values())
        r["arr_rate"] = sum(t["arr_rate"] for t in ts) if all(t["arr_rate"] for t in ts) else None
        r["shed_frac"] = (sum(t["shed"] for t in ts) / sum(t["arrived"] for t in ts)
                          if all(t["arrived"] for t in ts) else None)
        r["lost_frac"] = (sum(t["shed"] + t["dropped"] for t in ts) / sum(t["arrived"] for t in ts)
                          if all(t["arrived"] for t in ts) else None)
        pw = power(f"{d}/power.csv")
        if pw is not None:
            r["power_w"] = pw
            served = sum(t["n"] for t in ts)
            span = dur - START[0]      # same window as the completions it is divided by
            r["energy_per_served_j"] = pw * span / max(served, 1)
            met = r["goodput_tight"] * span
            r["energy_per_met_j"] = (pw * span / met) if met > 0 else None
        res[os.path.basename(os.path.normpath(d))] = r
    out = a.out or f"{a.root}/all_results3w.json"
    json.dump(res, open(out, "w"), indent=1)
    print(f"{len(res)} runs -> {out}")


if __name__ == "__main__":
    main()
