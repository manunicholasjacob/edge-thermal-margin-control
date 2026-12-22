# Edge Thermal-Margin Control: a Matched-Baseline Study

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21844861.svg)](https://doi.org/10.5281/zenodo.21844861)

Reproducible artifact for **"When Thermal-Margin Control Helps and When It Hurts: A
Matched-Baseline Study of Convex Allocation for Multi-Tenant Edge Inference"**.

**Status, 22 December 2026:** Not under review. IEEE Transactions on Mobile Computing rejected
the manuscript on 21 December 2026, and that journal does not accept resubmissions. The reviewers
asked for three experiments the September data cannot answer; they are designed, with their
predictions fixed before any run, in `december-2026/` (see `december-2026/PREREG.md`) and are
running on the same board. Earlier history: desk-rejected by IEEE TSUSC on scope (10 Oct 2026);
an earlier, shorter version was desk-rejected by IEEE Embedded Systems Letters on 3 September 2026
as too large for the Letter format; the IEEE Internet of Things Journal rejected the original with
a bar on revisions.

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
result. Practitioner rule: enforce thermal caps by request-level admission, not duty throttling,
and skip the per-tenant solver if throttling is used.

**Correction, December 2026.** The single matched/convex goodput ratio of 1.01 in
`paper/numbers_v3.tex` (`\npMatchRatio`) was described as holding where the cap binds. It does
not. It is the mean of two medium-load ratios (homogeneous 1.03, heterogeneous 0.99), and five of
the six replay pairs behind it never reached the cap. In the pairs where the cap did bind, goodput
under the tight SLA is near zero for both controllers, so the comparison there is between two
collapsed systems. `december-2026/numbers_pairs.tex` (from `december-2026/fill_pairs.py`) lists
every pair with its thermal state. With proportional duty curves and equal per-tenant load, the
convex allocator splits the budget equally by construction, so matched reproducing it in these
data is expected rather than a finding. The request-level admission rule above was advice, not a
tested result; experiment E3 in `december-2026/` tests it.

The March 2026 logs and the superseded manuscript are retained under `legacy/` for provenance.

## Contents

```
paper/main_v3_matched.pdf    the revised letter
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

Analysis needs only numpy:

```bash
python scripts/fill_numbers.py       # numbers_v3.tex
python scripts/fill_robustness.py    # numbers_robust.tex
python scripts/fill_generality.py    # numbers_generality.tex
python scripts/fill_energy.py        # numbers_energy.tex
python scripts/gen_fig_matched.py
```

The manuscript includes all four macro files, and they are committed here as generated. Running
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
