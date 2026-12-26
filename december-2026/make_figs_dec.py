#!/usr/bin/env python3
"""Figures for the December 2026 campaign, from the windowed analysis and the model check.

fig_enforce.pdf  E3: goodput, worst-tenant p99 and mean temperature per load and arm (runs as dots)
fig_decomp.pdf   Block F: goodput and mean temperature per cell and arm (runs as dots)
fig_feedback.pdf E2: late budget and cap exceedance by seed and gain (runs as dots)
fig_alloc.pdf    profile A, primary cap: per-tenant goodput by block and arm, offered rates marked
fig_horizon.pdf  E3 (180 s) vs E8 (600 s) worst-tenant p99, high load
fig_slak.pdf     E3 goodput against the SLA multiplier k
fig_model.pdf    predicted vs measured goodput (model_dec.py)
Usage: make_figs_dec.py <all_results3w.json> <model_dec.json> <calib.json> <outdir>
"""
import json, os, sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np

R = json.load(open(sys.argv[1]))
M = json.load(open(sys.argv[2]))
CAL = json.load(open(sys.argv[3]))
OUT = sys.argv[4]
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.bbox": "tight", "pdf.fonttype": 42})
COL = {"SHED": "#1b7a4b", "SPLIT-DUTY": "#c22b30", "UNCAPPED": "#54627a", "SPLIT-DUTY+DROP": "#e08a2c",
       "SHED-NOCAP": "#5fa8d3", "DVFS": "#7b4fa0", "CONVEX-DUTY": "#2e6da8", "REPLAY": "#a9670a",
       "SHED-CONVEX": "#6446c8", "SHED-QD": "#0f5132", "DVFS+DROP": "#d4a017"}
MAP = {"shed": "SHED", "admission": "SPLIT-DUTY", "equal": "UNCAPPED", "convex": "CONVEX-DUTY",
       "matched": "REPLAY", "shedconvex": "SHED-CONVEX", "SHED": "SHED", "SPLITDUTY": "SPLIT-DUTY",
       "SPLITDUTYDROP": "SPLIT-DUTY+DROP", "SHEDNOCAP": "SHED-NOCAP", "DVFS": "DVFS", "UNCAPPED": "UNCAPPED",
       "SHEDQD": "SHED-QD", "DVFSDROP": "DVFS+DROP"}
caps = {"primary": round(CAL["idle_temp_c"] + 0.60 * (CAL["soak_temp_c"] - CAL["idle_temp_c"]), 1),
        "tight": round(CAL["idle_temp_c"] + 0.35 * (CAL["soak_temp_c"] - CAL["idle_temp_c"]), 1)}


def sel(block, **kw):
    return [r for r in R.values() if r["config"]["block"] == block and
            all(r["config"].get(a) == b for a, b in kw.items())]


def dots(ax, x, v, color, w=0.22, marker="o"):
    if not v:
        return
    jit = np.linspace(-w / 2, w / 2, len(v)) if len(v) > 1 else [0]
    ax.scatter(np.array(jit) + x, v, s=9, color=color, alpha=0.85, zorder=3, marker=marker, linewidths=0)
    ax.hlines(np.mean(v), x - w * 0.8, x + w * 0.8, color=color, lw=1.6, zorder=4)


gp = lambda r: r["goodput_tight"]
p99 = lambda r: r["p99_worst_ms"] / 1000
tm = lambda r: r["controller"]["T_mean"]

# ---- enforcement (E3)
fig, ax = plt.subplots(1, 3, figsize=(7.2, 2.3))
loads = ["med", "high", "extreme"]
arms = [("shed", -0.27), ("admission", 0.0), ("equal", 0.27)]
for j, l in enumerate(loads):
    for mode, off in arms:
        rs = sel("E3", load=l, mode=mode)
        c = COL[MAP[mode]]
        dots(ax[0], j + off, [gp(r) for r in rs], c)
        dots(ax[1], j + off, [p99(r) for r in rs], c)
        dots(ax[2], j + off, [tm(r) for r in rs], c)
for a, lab in zip(ax, ["tight-SLA goodput (req/s)", "worst-tenant p99 (s)", "mean temperature (\u00b0C)"]):
    a.set_xticks(range(3)); a.set_xticklabels(["medium", "high", "extreme"]); a.set_ylabel(lab)
ax[1].set_yscale("log")
ax[2].axhline(caps["primary"], ls="--", color="k", lw=0.8)
for t, a in zip("abc", ax):
    a.set_title(f"({t})", loc="left", fontsize=8)
for mode, _ in arms:
    ax[0].scatter([], [], color=COL[MAP[mode]], s=12, label=MAP[mode])
ax[0].legend(frameon=False, fontsize=7)
fig.tight_layout()
fig.savefig(f"{OUT}/fig_enforce.pdf")
plt.close(fig)

# ---- Block F
F = sel("F")
if F:
    farms = ["UNCAPPED", "SPLITDUTY", "SPLITDUTYDROP", "SHED", "SHEDNOCAP", "DVFS"]
    farms = [a for a in farms if sel("F", arm=a)]
    cells = [("tight", "med", "(a) tight cap, medium"), ("primary", "med", "(b) primary cap, medium"),
             ("primary", "high", "(c) primary cap, high")]
    fig, ax = plt.subplots(2, 3, figsize=(7.2, 4.0), sharex="col")
    for j, (cap, load, lab) in enumerate(cells):
        for i, a in enumerate(farms):
            rs = sel("F", cap_name=cap, load=load, arm=a)
            dots(ax[0, j], i, [gp(r) for r in rs], COL[MAP[a]], w=0.4)
            dots(ax[1, j], i, [tm(r) for r in rs], COL[MAP[a]], w=0.4)
        ax[1, j].axhline(caps[cap], ls="--", color="k", lw=0.8)
        ax[0, j].set_title(lab, fontsize=8)
        ticks, labs = list(range(len(farms))), [MAP[a] for a in farms]
        # Block H (a later session) in cells (a) and (c), right of a separator
        hx = len(farms) + 0.6
        for i, a in enumerate(("DVFSDROP", "SHED")):
            rs = sel("H", cap_name=cap, load=load, arm=a)
            if rs:
                dots(ax[0, j], hx + i, [gp(r) for r in rs], COL[MAP[a]], w=0.4, marker="s")
                dots(ax[1, j], hx + i, [tm(r) for r in rs], COL[MAP[a]], w=0.4, marker="s")
        if sel("H", cap_name=cap, load=load):
            for rr in (0, 1):
                ax[rr, j].axvline(len(farms) - 0.2, color="0.6", lw=0.6)
            ticks += [hx, hx + 1]; labs += ["H: " + MAP["DVFSDROP"], "H: SHED"]
        ax[0, j].set_ylim(bottom=0)      # after the Block H points, so the upper limit covers them
        ax[1, j].set_xticks(ticks)
        ax[1, j].set_xticklabels(labs, rotation=60, ha="right", fontsize=6.5)
    ax[0, 0].set_ylabel("tight-SLA goodput (req/s)"); ax[1, 0].set_ylabel("mean temperature (\u00b0C)")
    fig.tight_layout()
    fig.savefig(f"{OUT}/fig_decomp.pdf")
    plt.close(fig)

# ---- feedback (E2)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.3))
cells = [(sf, ki) for sf in (1.0, 1.3) for ki in (0.05, 0.0)]
labels = [f"{'law' if sf == 1.0 else '1.3x law'}\n{'feedback' if ki else 'no feedback'}" for sf, ki in cells]
for j, (load, color, off) in enumerate((("med", "#2e6da8", -0.18), ("high", "#c22b30", 0.18))):
    for i, (sf, ki) in enumerate(cells):
        rs = sel("E2", load=load, seed_factor=sf, ki=ki)
        dots(ax[0], i + off, [r["controller"]["budget_late_median"] for r in rs], color, w=0.18)
        dots(ax[1], i + off, [r["controller"]["cap_exceed_frac"] * 100 for r in rs], color, w=0.18)
    ax[0].scatter([], [], color=color, s=12, label={"med": "medium", "high": "high"}[load])
for a in ax:
    a.set_xticks(range(4)); a.set_xticklabels(labels, fontsize=7)
ax[0].set_ylabel("late budget (core-units)"); ax[1].set_ylabel("seconds above cap + 0.5 \u00b0C (%)")
ax[0].legend(frameon=False, title="load", fontsize=7)
for t, a in zip("ab", ax):
    a.set_title(f"({t})", loc="left", fontsize=8)
fig.tight_layout()
fig.savefig(f"{OUT}/fig_feedback.pdf")
plt.close(fig)

# ---- allocation, profile A, primary cap, by block
spec = [("E1", "admission", {}, "E1\nSPLIT-DUTY"), ("E1", "matched", {}, "E1\nREPLAY"),
        ("E1", "convex", {}, "E1\nCONVEX"), ("E4", "convex", {"period": 100000}, "E4 100 ms\nCONVEX"),
        ("E4", "convex", {"period": 10000}, "E4 10 ms\nCONVEX"), ("E5", "convex", {}, "E5 10 ms\nCONVEX"),
        ("E9", "admission", {}, "E9\nSPLIT-DUTY"), ("E9", "convex", {}, "E9 floor 0.4\nCONVEX"),
        ("E7", "shed", {}, "E7\nSHED"), ("E7", "shedconvex", {}, "E7\nSHED-CONVEX")]
tenants = [("mnv2", "#1b7a4b"), ("resnet18", "#c22b30"), ("squeezenet", "#2e6da8")]
keep, vals = [], []
for blk, mode, extra, nm in spec:
    rs = sel(blk, mode=mode, profile="profA", cap_name="primary", **extra)
    if not rs:
        continue
    keep.append(nm)
    vals.append([np.mean([[t for k, t in r["tenants"].items() if k.endswith(tn)][0]["goodput_tight"] for r in rs])
                 for tn, _ in tenants])
fig, ax = plt.subplots(figsize=(7.2, 2.6))
bottom = np.zeros(len(keep))
for i, (tn, c) in enumerate(tenants):
    v = np.array([row[i] for row in vals])
    ax.bar(range(len(keep)), v, bottom=bottom, label={"mnv2": "MobileNetV2", "resnet18": "ResNet-18", "squeezenet": "SqueezeNet"}[tn], color=c, alpha=0.85)
    bottom += v
ax.set_xticks(range(len(keep))); ax.set_xticklabels(keep, fontsize=6.5)
ax.set_ylabel("tight-SLA goodput (req/s)")
any_r = sel("E1", profile="profA", cap_name="primary")
if any_r:
    off = any_r[0]["config"]["rates"]
    tot = 0
    for tn, c in tenants:
        tot += off[tn]
    ax.axhline(off["mnv2"] + off["squeezenet"], ls=":", color="k", lw=0.8)
    ax.text(len(keep) - 0.4, off["mnv2"] + off["squeezenet"], " offered, light+medium", fontsize=6, va="bottom", ha="right")
ax.set_ylim(0, max(list(bottom) + [1]) * 1.45)
ax.legend(frameon=False, fontsize=7, ncol=3, loc="upper left")
fig.tight_layout()
fig.savefig(f"{OUT}/fig_alloc.pdf")
plt.close(fig)

# ---- horizon
fig, ax = plt.subplots(figsize=(3.4, 2.3))
for i, mode in enumerate(("shed", "admission", "equal")):
    a = [p99(r) for r in sel("E3", load="high", mode=mode)]
    b = [p99(r) for r in sel("E8", mode=mode)]
    c = COL[MAP[mode]]
    ax.scatter([180] * len(a), a, color=c, s=9); ax.scatter([600] * len(b), b, color=c, s=9)
    if a and b:
        ax.plot([180, 600], [np.mean(a), np.mean(b)], color=c, label=MAP[mode], lw=1)
ax.set_xlabel("run length (s)"); ax.set_ylabel("worst-tenant p99 (s)"); ax.set_yscale("log")
ax.set_xticks([180, 600]); ax.legend(frameon=False, fontsize=7)
fig.savefig(f"{OUT}/fig_horizon.pdf")
plt.close(fig)

# ---- SLA multiplier (E3 top row, Block F bottom row)
ks = ["1.5", "2.0", "2.5", "3.0", "4.0", "6.0", "8.0", "10.0"]
R60 = None
_f60 = sys.argv[1].replace("all_results3w.json", "all_results3w_from60.json")
if os.path.exists(_f60) and sel("H"):
    R60 = json.load(open(_f60))
nrow = 3 if R60 else 2
fig, ax = plt.subplots(nrow, 3, figsize=(7.2, 2.1 * nrow), sharey="row")
for j, l in enumerate(loads):
    for mode in ("shed", "admission", "equal"):
        rs = sel("E3", load=l, mode=mode)
        if rs:
            ax[0, j].plot([float(k) for k in ks], [np.mean([r["goodput_k"][k] for r in rs]) for k in ks],
                          marker="o", ms=2.5, color=COL[MAP[mode]], label=MAP[mode], lw=1)
    ax[0, j].set_title("E3 " + {"med": "medium", "high": "high", "extreme": "extreme"}[l], fontsize=8)
fcells = [("tight", "med", "F (a) tight cap, medium"), ("primary", "med", "F (b) primary cap, medium"),
          ("primary", "high", "F (c) primary cap, high")]
for j, (cap, load, lab) in enumerate(fcells):
    for arm in ("SHED", "SPLITDUTY", "SPLITDUTYDROP", "DVFS", "UNCAPPED"):
        rs = sel("F", cap_name=cap, load=load, arm=arm)
        if rs:
            ax[1, j].plot([float(k) for k in ks], [np.mean([r["goodput_k"][k] for r in rs]) for k in ks],
                          marker="o", ms=2.5, color=COL[MAP[arm]], label=MAP[arm], lw=1)
    ax[1, j].set_title(lab, fontsize=8)
if R60:
    hr_any = bool(sel("HR"))
    hcells = [("tight", "med", ("H and HR" if hr_any else "H") + " (a) tight cap, medium, from 60 s"),
              ("primary", "high", ("H and HR" if hr_any else "H") + " (c) primary cap, high, from 60 s")]
    for j, (cap, load, lab) in enumerate(hcells):
        for blk, ls, mk in (("H", "-", "s"), ("HR", "--", "^")):
            for arm in ("DVFSDROP", "SHED"):
                rs = [R60[r["config"]["run_id"]] for r in sel(blk, cap_name=cap, load=load, arm=arm) if r["config"]["run_id"] in R60]
                if rs:
                    ax[2, j].plot([float(k) for k in ks], [np.mean([r["goodput_k"][k] for r in rs]) for k in ks],
                                  marker=mk, ms=2.5, ls=ls, color=COL[MAP[arm]], label=f"{blk}: {MAP[arm]}", lw=1)
        ax[2, j].set_title(lab, fontsize=8)
    ax[2, 2].axis("off")
    ax[2, 0].set_ylabel("goodput (req/s)"); ax[2, 0].legend(frameon=False, fontsize=6)
for a in ax.flat:
    if not a.axison:
        continue
    a.axvline(2.5, ls=":", color="k", lw=0.7); a.set_xscale("log")
    a.set_xticks([1.5, 2.5, 4, 6, 10]); a.set_xticklabels(["1.5", "2.5", "4", "6", "10"])
    a.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
for a in ax[-1]:
    a.set_xlabel("SLA multiplier k")
if R60:
    ax[1, 2].set_xlabel("SLA multiplier k")
ax[0, 0].set_ylabel("goodput (req/s)"); ax[1, 0].set_ylabel("goodput (req/s)")
ax[0, 0].legend(frameon=False, fontsize=6.5)
if R60:      # the free bottom-right panel holds the Block F legend, clear of the curves
    _h, _l = ax[1, 0].get_legend_handles_labels()
    ax[2, 2].legend(_h, _l, frameon=False, fontsize=7, title="Block F arms", title_fontsize=7, loc="center")
else:
    ax[1, 0].legend(frameon=False, fontsize=6)
fig.tight_layout()
fig.savefig(f"{OUT}/fig_slak.pdf")
plt.close(fig)

# ---- model check
fig, ax = plt.subplots(figsize=(3.6, 3.2))
seen = set()
for rid, m in M.items():
    if rid not in R:
        continue
    c = R[rid]["config"]
    name = MAP[c.get("arm") or c["mode"]]
    ax.scatter(m["total"], R[rid]["goodput_tight"], s=10, color=COL[name], alpha=0.8,
               label=name if name not in seen else None, linewidths=0,
               marker={"E3": "o", "E6": "s", "E8": "D", "F": "^", "G": "v"}[c["block"]])
    seen.add(name)
mx = max([1] + [max(m["total"], R[r]["goodput_tight"]) for r, m in M.items() if r in R]) * 1.05
ax.plot([0, mx], [0, mx], color="k", lw=0.7)
ax.set_xlabel("predicted goodput (req/s)"); ax.set_ylabel("measured goodput (req/s)")
ax.legend(frameon=False, fontsize=6)
fig.tight_layout()
fig.savefig(f"{OUT}/fig_model.pdf")
plt.close(fig)
print("figures written to", OUT)
