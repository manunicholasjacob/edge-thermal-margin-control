# Edge Thermal-Margin Control: a Matched-Baseline Study

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21844861.svg)](https://doi.org/10.5281/zenodo.21844861)

Reproducible artifact for **"A Thermal Cap Is a Queueing Decision: Request Dropping, Clock Limits and CPU
Quotas for Multi-Tenant Inference on a Raspberry Pi 5"** (earlier titles: "A Thermal Cap Is a Queueing
Decision: Shedding Versus Throttling for Multi-Tenant Inference on a Raspberry Pi 5"; "When Thermal-Margin
Control Helps and When It Hurts").

**Status, 26 December 2026:** a revised manuscript is in preparation; it is not under review. The
December 2026 campaign (blocks E1 to E9, F, G, H and HR in `december-2026/`) is complete; its results are
summarized below and its data are in `december-2026/results/`. Release v3.0.0 (version DOI 10.5281/zenodo.25615258) archives blocks E1 to G; release v3.1.0 (10.5281/zenodo.25631371) adds Block H.
Release v3.2.0 adds Block HR (raw logs in `december-2026/results/logs_HR.tgz`, 1.4 MB) and the analysis behind the
revised manuscript; its version DOI is listed in `CITATION.cff` once Zenodo has archived the release.

## December 2026 results

The December campaign ran 440 gated runs on the same Raspberry Pi 5 in pre-registered blocks. Each block's
design and predictions were pushed before its first run (GitHub's server-side push times, UTC):

| Blocks | Commit | Pushed | First run |
|---|---|---|---|
| E1, E2, E3 (and probe P) | `b26426a` | 2026-12-22 00:56:58 | 2026-12-22 01:16:26 |
| E4 | `f72d713` | 2026-12-23 13:59:13 | 2026-12-23 13:59:22 |
| E5 to E8 | `9f19c95` | 2026-12-23 14:05:07 | 2026-12-23 16:43:14 |
| E9 | `85c3896` | 2026-12-23 21:51:53 | 2026-12-24 00:02:59 |
| F, G | `43296de` | 2026-12-23 22:53:01 | 2026-12-24 01:38:43 |
| E9 replay rerun (harness fix) | `2a65d20` | 2026-12-24 00:35:14 | 2026-12-24 01:24:14 |
| H | `fd8ca19` | 2026-12-25 02:48:53 | 2026-12-25 02:50:24 |
| HR (Block H rerun) | `cbc3409` | 2026-12-26 01:49:28 | 2026-12-26 02:34:06 |

Arm names used below: UNCAPPED (`equal`), SPLIT-DUTY (`admission`, equal split of the feedback budget as
`cpu.max` quotas), CONVEX-DUTY (`convex`), REPLAY (`matched`), SHED (budget enforced as admitted request
rates), SPLIT-DUTY+DROP, SHED-NOCAP, DVFS, SHED-QD (Blocks F and G), DVFS+DROP (Blocks H and HR). Goodput counts requests completed within
2.5 times the tenant's solo median service time, per second, over the controlled window (20 s to 180 s).

- **Enforcement (E3).** At the 53.9 C cap and medium load, SHED served 23.8 req/s within the SLA, SPLIT-DUTY
  9.4 and the uncapped board 22.2. At high and extreme load SHED served 27.9 to 30.8 req/s and SPLIT-DUTY
  almost none, at the same mean temperature. These high-load cells are overloaded even without a cap.
- **Why (Block F).** At the tight cap and medium load, where the uncapped board is stable, adding a deadline
  drop to the same CPU quota (SPLIT-DUTY+DROP) served 20.3 req/s against SHED's 24.4 and SPLIT-DUTY's 0.0.
  The pre-registered test that SHED would beat SPLIT-DUTY+DROP by more than its spread failed: the gap is
  mostly queue discipline, not the actuator. A frequency ceiling (DVFS) held the cap without rejecting
  requests and served 12.7 req/s there.
- **Frequency ceiling with a deadline drop (Block H).** The model predicted that DVFS+DROP would stay below
  SHED; it did not, and all four Block H predictions failed. After the first minute the two arms met about
  as many deadlines: the paired difference (DVFS+DROP minus SHED, 60 to 180 s, t interval, n = 4) was
  +2.0 [-0.5, +4.6] req/s at the tight cap and medium load and +1.5 [-0.2, +3.1] at the primary cap and high
  load. Over the full window the second cell shows +8.0 [+6.1, +9.9], almost all of it from the first
  minute: on a cool board SHED's budget reached its ceiling, SHED admitted every arrival, and queues of up
  to 152 requests missed the target while they drained. The drop rule kept DVFS+DROP from building that
  backlog, and it completed more requests in both cells. In the same cell of Block F, SPLIT-DUTY+DROP served
  as much in the first minute, so the start-up gain comes from the drop, not the clock. The ranking depends on
  the SLA multiplier: from 60 s, SHED served more at k = 1.5 and 2 and DVFS+DROP more from k = 3 (the drop
  threshold was set for k = 2.5). The paper adopts a weaker form of the registered guidance change: near
  k = 2.5 and where the clock can be lowered, a frequency ceiling with a deadline drop is at least as good a
  choice as rejection.
- **Governor check (Block HR).** Block H ran with a load-following CPU governor, which the harness neither
  set nor checked. Block HR repeated its 16 runs with the governor set to `performance` and read back around
  every run (all 16 passed, 0 seconds off the clock). From 60 s, DVFS+DROP was non-inferior to SHED in both
  cells (difference +2.4 [+1.8, +3.0] and -1.0 [-2.6, +0.6] req/s), and at k = 2 SHED again served more.
  The one failed prediction (R5): with the clock fixed, SHED completed fewer requests per second than in
  Block H. Logs: `results/logs_HR.tgz`.
- **Rate sizing (Block G).** With three identical tenants, SHED left multi-second tails; adding a
  queueing-delay test (SHED-QD) kept every worst-tenant p99 at 0.12 s and raised goodput from 20.3 to 31.6
  req/s at high load.
- **Allocation (E1, E4, E5, E7, E9).** No convex per-tenant split beat an equal split of the same feedback
  budget. REPLAY is not temperature-matched under unequal demand. A duty floor of 0.4 raised the light
  tenant to 2.36 of its 2.92 req/s offered (E9).
- **Budget (E2).** At high load integral feedback, not the calibrated law, set the budget; at medium load
  the evidence is mixed.

Every prediction and its verdict, generated from the data (`december-2026/results/VERDICTS.md`). Grading is strict: a criterion that failed in any registered cell is FAILED; non-binding cells are NOT DIAGNOSTIC or CONTROL.

| Block | Prediction (abridged) | Observed | Verdict |
|---|---|---|---|
| E1 | CONVEX-DUTY beats REPLAY and SPLIT-DUTY by more than REPLAY's spread, both profiles, both caps | C/R/S means: pA: 12.3/10.2/14.8; pB: 10.3/8.5/10.7; tA: 4.2/3.0/10.2; tB: 2.3/1.3/6.3 (n=4 each); 0 of 4 cells | FAILED |
| E1 | REPLAY and SPLIT-DUTY tie within REPLAY's spread | 1 of 4 cells tie; held in: pA | FAILED |
| E1 | Predicted goodput (e1_profiles.json), profile A primary: CONVEX-DUTY 21.9, equal split 2.9 | observed 12.3 and 14.8 | FORECAST, NO CRITERION |
| E2 | With feedback both seeds settle within 0.15 core-units (medium load) | 2.07 vs 2.25, gap 0.18 (n=4+4) | FAILED |
| E2 | With feedback both seeds settle within 0.15 core-units (high load) | 1.51 vs 1.52, gap 0.02 (n=4+4) | CONFIRMED |
| E2 | With feedback both seeds reach the same cap adherence (no threshold registered) | seconds above cap+0.5 C, law vs 1.3x seed: medium 34 vs 28%; high 23 vs 24% | NO CRITERION |
| E2 | No feedback, high load: 1.3x seed above cap in more than half of the seconds | exceedance 99% (n=4) | CONFIRMED |
| E2 | No feedback, high load: law seed stays near the cap (threshold set in analysis: under half of the seconds) | exceedance 65%, mean 54.55 C (n=4) | FAILED |
| E3 | High and extreme load: most SHED completions meet the tight SLA while SPLIT-DUTY's p99 is seconds (``most'' read as more than half; in-process generator) | SHED SLA-met share of completions 87% or more; SPLIT-DUTY p99 46 to 91 s (n=8+8) | CONFIRMED |
| E3 | SHED's mean temperature within 0.5 C of the cap | 53.85 to 54.02 C (n=12) | CONFIRMED |
| E3 | SHED's violations are rejections, not late completions (high, extreme) | rejections are 82% or more of violations | CONFIRMED |
| E4 | 10 ms period: light tenant under CONVEX-DUTY within 20% of its offered rate | 0.86 of 2.92 req/s offered (100 ms: 1.31; n=4) | FAILED |
| E4 | 10 ms period, profile A: CONVEX-DUTY at least SPLIT-DUTY | 10.9 vs 14.6 req/s (n=4+4) | FAILED |
| E4 | 100 ms period: E1 replicates (SPLIT-DUTY above CONVEX-DUTY) | 2 of 2 profiles | CONFIRMED |
| E5 | As E4's 10 ms arm at both caps: light tenant within 20% of offered | primary: 1.01 of 2.92; tight: 0.00 of 2.92 (n=4 each) | FAILED |
| E5 | As E4's 10 ms arm: CONVEX-DUTY at least SPLIT-DUTY in profile A, both caps | primary: 12.6 vs 15.6; tight: 2.0 vs 8.8 | FAILED |
| E6 | Where the cap binds, SHED's goodput exceeds SPLIT-DUTY's | 25.8 vs 0.0; 26.7 vs 0.0; 25.2 vs 0.0; 24.6 vs 0.0 (4 binding cells by the rule in the caption, n=3 each) | CONFIRMED |
| E6 | Where the cap binds, SHED's served p99 under 1 s | 6 of 12 SHED runs; held in the two heterogeneous tight-cap cells; homogeneous high and extreme 2.5 to 29.7 s (in-process generator) | FAILED |
| E6 | Where the cap binds, mean temperatures within 0.5 C | 4 of 4 cells | CONFIRMED |
| E6 | On-off arrivals, medium load: SHED and SPLIT-DUTY tie (margin set in analysis) | 16.9 vs 16.9 req/s; TOST at 5, 10, 15% margins: passes, passes, passes; every run at the three-core budget ceiling (n=3+3) | CONTROL (cap did not bind) |
| E7 | Profile A: SHED-CONVEX beats SHED by more than SHED's spread | 17.4 vs 17.5; SHED late budget 3.00 to 3.00 of 3 (n=4+4) | NOT DIAGNOSTIC (criterion not met) |
| E7 | Profile B: SHED-CONVEX beats SHED by more than SHED's spread | 11.7 vs 12.4; SHED late budget 2.60 to 3.00 of 3 (n=4+4) | NOT DIAGNOSTIC (criterion not met) |
| E8 | SPLIT-DUTY p99 at 600 s at least twice its 180 s value | 132 to 137 s vs E3 mean 50 s and own first 180 s 46, 51 s (n=2) | CONFIRMED |
| E8 | SHED p99 at 600 s within 25% of its 180 s value | 0.45 and 0.95 s; against the E3 mean 0.42 s: 1 of 2 runs; against each run's own first 180 s (1.09, 0.46 s): 2 of 2 (in-process generator) | FAILED |
| E9 | Duty floor 0.4: light tenant reaches 80% of its offered rate (profile A; graded on the cell mean) | 2.36 of 2.92 req/s, cell mean 80.9%; per run 75.7, 78.7, 83.4, 85.7% (2 of 4 at or above 80%); against realized arrivals 78.7% (n=4) | CONFIRMED |
| E9 | CONVEX-DUTY with floor within SPLIT-DUTY's max-min range, not above it | A: 12.7 vs 14.8 to 16.6; B: 11.0 vs 10.4 to 11.9; held in: B | FAILED |
| F | F1: cell (a), SHED beats SPLIT-DUTY+DROP by more than its spread, temperatures within 0.5 C | 24.4 vs 20.3 req/s; 50.69 vs 50.65 C (n=4+4) | FAILED |
| F | F2: SPLIT-DUTY+DROP at least SPLIT-DUTY in every cell | (a) 20.3 vs 0.0; (b) 29.1 vs 15.8; (c) 26.6 vs 0.0 | CONFIRMED |
| F | F3: cell (c), SHED-NOCAP beats SHED and runs more than 0.5 C above the cap | 19.2 vs 27.2 req/s; 56.16 C (n=4+4) | FAILED |
| F | F3: cells (a), (b), SHED-NOCAP sheds under 2% and lies within UNCAPPED's range | (a) shed 0.8%, 22.43 vs 21.17 to 22.71; (b) shed 0.8%, 22.64 vs 21.62 to 22.63; held in: (a) | FAILED |
| F | F4: DVFS at least SPLIT-DUTY everywhere, below SHED in (a) and (c) | (a) 12.73 vs 0.00 and 24.4; (b) 21.03 vs 15.81 and 21.9; (c) 0.008 vs 0.011 and 27.2; held in: (a), (b) | FAILED |
| F | F5: arrival rates of SPLIT-DUTY and SHED within 0.5%; cell (c) goodput within 15% of E3 | arrival schedules identical by seed (0.00%); SHED 27.2 vs 28.1; SPLIT-DUTY 0.011 vs 0.002 req/s, both near zero but outside a relative 15%; held in: arrivals, SHED | FAILED |
| G | G1: SHED-QD served p99 under 1 s in all runs and goodput at least SHED's | high: p99 up to 0.12 s, 31.6 vs 20.3; extreme: p99 up to 0.12 s, 33.0 vs 21.4 (n=3+3) | CONFIRMED |
| H | H1: cell (a), DVFS+DROP goodput below SHED's (same session) | 26.4 vs 24.2 req/s (n=4+4) | FAILED |
| H | H2: cell (c), DVFS+DROP goodput below SHED's (same session) | 29.9 vs 21.9 req/s (n=4+4) | FAILED |
| H | H3: DVFS+DROP completes more than SHED in both cells, mean temperatures within 0.5 C | (a) 30.2 vs 27.2 req/s, 50.43 vs 50.69 C; (c) 37.3 vs 36.2 req/s, 53.51 vs 54.09 C | FAILED |
| H | H4: model prediction for DVFS+DROP within 3 req/s of the measured cell mean | (a) predicted 21.0, measured 26.4; (c) predicted 15.6, measured 29.9 | FAILED |
| HR | R1: every Block HR run passes the governor and clock checks; no ABORT | 16 of 16 runs; 0 controlled seconds off the clock | CONFIRMED |
| HR | R2: cell (a), from 60 s, DVFS+DROP non-inferior to SHED (margin 10% of SHED, p<0.05) | difference +2.4 req/s, p=0.0001 (n=4+4) | CONFIRMED |
| HR | R3: cell (c), from 60 s, DVFS+DROP non-inferior to SHED (margin 10% of SHED, p<0.05) | difference -1.0 req/s, p=0.018 (n=4+4) | CONFIRMED |
| HR | R4: at k = 2, from 60 s, SHED's mean goodput exceeds DVFS+DROP's in both cells | (a) 20.5 vs 19.1 req/s; (c) 25.1 vs 19.1 req/s | CONFIRMED |
| HR | R5: SHED's completed rate from 60 s at least its Block H value in both cells | (a) 23.0 vs 27.4 req/s; (c) 31.0 vs 33.6 req/s | FAILED |
| HR | R6: each arm's tight-SLA goodput from 60 s within 10% of its Block H cell mean | (a) DVFS+DROP 24.5 vs 26.5; (a) SHED 22.1 vs 24.4; (c) DVFS+DROP 27.1 vs 29.4; (c) SHED 28.1 vs 27.9 | CONFIRMED |

Harness note: the two E9 REPLAY runs of replication 1 failed before starting because the harness looked for
the replayed run under the wrong name; they were rerun unchanged after a note pushed in `2a65d20`.

Data and analysis (`december-2026/`): `results/logs_dec2026.tgz` (per-request and per-second logs of the
first 408 runs, calibration, campaign log), `results/logs_H.tgz` (the 16 Block H runs; extract next to the
first archive), `results/logs_HR.tgz` (the 16 Block HR runs), `results/all_results3w.json` (windowed per-run analysis,
`analyze3w.py`), `results/model_dec.json` and `results/model_dec_H.json` (queueing-model check and the Block H rerun, `model_dec.py`), `results/numbers_dec.tex`
(every December number in the manuscript, `fill_dec.py`). To regenerate (needs numpy, scipy and matplotlib):

```bash
mkdir -p /tmp/dec
tar xzf december-2026/results/logs_dec2026.tgz -C /tmp/dec   # logs/, calib.json, e1_profiles.json
tar xzf december-2026/results/logs_H.tgz -C /tmp/dec         # logs/H_* (Block H)
tar xzf december-2026/results/logs_HR.tgz -C /tmp/dec logs  # logs/HR_* (Block HR; its CAMPAIGN.log is in results/CAMPAIGN_HR.log)
python december-2026/analyze3w.py --root /tmp/dec --out all_results3w.json
python december-2026/analyze3w.py --start 60 --root /tmp/dec --out all_results3w_from60.json   # read by fill_dec and make_figs
python december-2026/model_dec.py /tmp/dec all_results3w.json model_dec.json      # also writes model_dec_H.json (Block H rerun)
python december-2026/pk_dec.py /tmp/dec all_results3w.json pk_dec.json
python december-2026/fill_dec.py all_results3w.json /tmp/dec/calib.json /tmp/dec/e1_profiles.json model_dec.json numbers_dec.tex
python december-2026/make_figs_dec.py all_results3w.json model_dec.json /tmp/dec/calib.json figures
```

`december-2026/build_dec.sh /tmp/dec out` runs the same steps plus the three robustness checks whose macros close
`numbers_dec.tex` (gate-flag exclusion, original window, counting from 60 s); its output matches the committed file.


## Correction notice (September 2026)

An earlier version of this repository and manuscript reported that a convex thermal-margin
controller achieved zero SLA violations and a 3.7x p99 tail-latency reduction in a moderate-load
regime. **That claim is retracted.** Three flaws in the original March 2026 evaluation caused it,
found during the revision that an IEEE ESL Area Editor's review prompted:

1. The "inference tenants" were synthetic matrix-multiply processes, although the manuscript
   described them as MobileNetV2 tenants.
2. The thermal cap was set to 46.0 C, 0.4 C above the platform's idle intercept, so the
   controller throttled tenants to near-idle by construction. The manuscript did not state the
   cap value.
3. Per-request latency was measured as service time under closed-loop saturating tenants, so
   queueing delay did not exist by construction. The tail "win" was an artifact of never
   counting waiting time.

The September 2026 campaign redoes the experiment with real single-threaded ONNX tenants
(MobileNetV2, ResNet-18, SqueezeNet), open-loop Poisson / on-off / saturating arrivals with
latency measured from arrival to completion, cgroup-v2 `cpu.max` duty enforcement, caps placed
inside the platform's measured thermal band, and the two baselines the question actually needs:

- **matched** replays the convex allocator's own per-second aggregate duty trace as an equal
  split, isolating tenant-level allocation at identical aggregate throttling;
- **admission** computes the same coupling-law + integral-feedback aggregate budget and splits it
  equally, with no solver and no rate curves.

**Findings.** Where the cap binds, matched and admission reproduce the convex allocator on
goodput, violation rate, and tail latency: the aggregate budget carries every effect, and
tenant-level convexity is redundant. Equal sharing dominates goodput and tails wherever the cap
binds; what the cap buys is temperature (roughly 4-5 C of T_max at high load); and under
open-loop load, duty throttling converts thermal margin into queue depth, inflating p99 by an
order of magnitude at medium load. No cap placement or arrival process reproduces the retracted
result. The December 2026 campaign above supersedes the practical guidance drawn from this campaign.

**Correction, December 2026.** The single matched/convex goodput ratio of 1.01 in
`paper/numbers_v3.tex` (`\npMatchRatio`) was described as holding where the cap binds. It does
not. It is the mean of two medium-load ratios (homogeneous 1.03, heterogeneous 0.99), and five of
the six replay pairs behind it never reached the cap. In the pairs where the cap did bind, goodput
under the tight SLA is near zero for both controllers, so the comparison there is between two
collapsed systems. `december-2026/numbers_pairs.tex` (from `december-2026/fill_pairs.py`) lists
every pair with its thermal state. With proportional duty curves and equal per-tenant load, the
convex allocator splits the budget equally by construction, so matched reproducing it in these
data is expected rather than a finding. This campaign did not test request-level admission;
experiment E3 in `december-2026/` does.

The March 2026 logs and the superseded manuscript are retained under `legacy/` for provenance.

## Contents

```
paper/main_v3_matched.pdf    the revised letter (superseded by the December 2026 manuscript)
figures/fig_matched.pdf      load sweep: goodput / p99 / T_max per policy
scripts/
  tenant2.py                 ONNX tenant: open-loop queue, arrival->completion latency
  controller2.py             five policies; cgroup cpu.max enforcement; law+feedback budget
  calib2.py                  idle intercept, 150 s soak, per-model duty->rate curves
  campaign2.py               the 124-run matrix, resumable
  analyze2.py                per-run aggregation -> all_results2.json
  energy2.py                 the energy campaign
  fill_numbers.py            -> paper/numbers_v3.tex
  fill_robustness.py         -> paper/numbers_robust.tex
  fill_generality.py         -> paper/numbers_generality.tex
  fill_energy.py             -> paper/numbers_energy.tex
  gen_fig_matched.py         the figure
data/
  all_results2.json          aggregated results, all runs
  calib.json                 campaign calibration
  logs/                      per-run directories, 124 runs, per-second controller traces
  logs_energy/               the energy campaign, 28 runs, power and latency traces
preheat/                     the preheat control and its runs
paper/
  numbers_v3.tex, numbers_robust.tex, numbers_generality.tex, numbers_energy.tex
                             generated, committed as generated
legacy/                      March 2026 campaign (superseded; see correction notice)
```

`data/logs/` was previously published flattened as `data/controller_traces/`, one CSV per run.
The per-run directory layout is what the analysis scripts expect, so the flattened copy has been
removed rather than kept alongside it. The bytes are unchanged.

## Reproduce

Analysis needs only numpy, and matplotlib for the figure:

```bash
python scripts/fill_numbers.py       # numbers_v3.tex
python scripts/fill_robustness.py    # numbers_robust.tex
python scripts/fill_generality.py    # numbers_generality.tex
python scripts/fill_energy.py        # numbers_energy.tex
python scripts/gen_fig_matched.py
```

The manuscript reads the first three; `numbers_energy.tex` belongs to the September letter. All four are
committed here as generated. Running
the four commands above and then `git diff` is therefore the check: it comes back empty.

An earlier version of this README said `fill_numbers.py` alone regenerated every number in the
manuscript. It does not; it writes one of the four macro files, and the other three scripts and
the data they read were not part of the release until now.

Re-running the campaign needs a Raspberry Pi 5 with onnxruntime, cvxpy, psutil, cgroup v2, and
sudo for cgroup process placement: `calib2.py` then `campaign2.py` (~7 hours).

## Citation

Manu Nicholas Jacob, 2026. MIT License. ORCID
[0009-0007-6589-6572](https://orcid.org/0009-0007-6589-6572).

## Preconditioning check (preheat/)

Four additional convex runs at medium load and the primary cap, run after the
main campaign at warmer daytime ambient (idle floor 48.5 C vs the calibrated
45.8 C), alternating idle-cooled starts with 300 s three-tenant pre-soaks
(`preheat2.py`). All four entered the binding state, the idle-cooled runs from
first ticks of 52.4-52.9 C, the same first-tick temperature at which an
overnight campaign run had stayed slack. Board history and ambient jointly set
the entry state; no start-time signal cleanly predicts it.

Note: in preheat_results.json, t_pre/t_start record board temperature when the
runner returned from preconditioning, before tenant warm-up; first-control-tick
temperatures are the first T_c row of each run controller.csv.
