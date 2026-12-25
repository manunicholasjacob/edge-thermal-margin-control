#!/usr/bin/env python3
"""Completeness check for Block H run directories (truncation after a near-full disk)."""
import glob, json, os, sys

root = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/thermal3/logs")
pat = sys.argv[2] if len(sys.argv) > 2 else "H_*"
bad_all = []
for d in sorted(glob.glob(os.path.join(root, pat))):
    rid = os.path.basename(d)
    bad = []
    def kv(p):
        out = {}
        try:
            for ln in open(p):
                if "=" in ln:
                    k, v = ln.strip().split("=", 1); out[k] = v
        except OSError:
            bad.append("missing " + os.path.basename(p))
        return out
    cfg = {}
    try:
        cfg = json.load(open(os.path.join(d, "config.json")))
    except Exception as e:
        bad.append("config.json unreadable")
    if not os.path.exists(os.path.join(d, "_DONE")):
        bad.append("no _DONE")
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if f not in ("_DONE", ".power_stop", "shed") and os.path.getsize(p) == 0:
            bad.append("zero-length " + f)
    # controller
    try:
        lines = open(os.path.join(d, "controller.csv")).read().splitlines()
        hdr = lines[0].split(","); last = lines[-1].split(",")
        if len(lines) - 1 < 181 or len(last) != len(hdr) or float(last[1]) < 179.0:
            bad.append("controller rows=%d last_t=%s ncol=%d/%d" % (len(lines) - 1, last[1], len(last), len(hdr)))
    except Exception as e:
        bad.append("controller.csv " + repr(e))
    # power
    try:
        pl = [l for l in open(os.path.join(d, "power.csv")).read().splitlines() if l]
        span = float(pl[-1].split(",")[0]) - float(pl[0].split(",")[0])
        if span < 180 or len(pl[-1].split(",")) != 2:
            bad.append("power span=%.1f" % span)
    except Exception as e:
        bad.append("power.csv " + repr(e))
    summ = []
    for lp in sorted(glob.glob(os.path.join(d, "latency_t*.csv"))):
        b = os.path.basename(lp)
        raw = open(lp).read()
        rows = raw.splitlines()
        if not raw.endswith("\n"):
            bad.append(b + " no trailing newline")
        n = len(rows) - 1
        lastf = rows[-1].split(",") if n > 0 else []
        last_t = float(lastf[0]) if len(lastf) == 6 else -1
        if len(lastf) != 6:
            bad.append(b + " last row malformed")
        g = kv(lp + ".gen"); m = kv(lp + ".meta")
        sch = int(g.get("scheduled", -1)); wr = int(g.get("written", -2))
        arr = int(m.get("arrived", -3))
        lost = sum(int(m.get(k, 0)) for k in ("dropped", "shed", "expired"))
        if sch != wr or arr != sch:
            bad.append(b + " scheduled=%d written=%d arrived=%d" % (sch, wr, arr))
        # at most one 500-request queue can remain unserved at the end
        if n + lost < arr - 501:
            bad.append(b + " rows=%d lost=%d arrived=%d" % (n, lost, arr))
        if last_t < 175:
            bad.append(b + " last_t=%.1f" % last_t)
        summ.append("%s:%d/%d t%.0f" % (b[8:].split(".")[0], n, arr, last_t))
    print("%-38s %s %s %s" % (rid, cfg.get("ts", "?"), "OK " if not bad else "BAD", " ".join(summ)))
    for x in bad:
        print("    ", x)
    if bad:
        bad_all.append(rid)
print("INCOMPLETE:", " ".join(bad_all) if bad_all else "none")
