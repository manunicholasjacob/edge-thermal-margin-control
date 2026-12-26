# December 2026 experiments: design and predictions, fixed before the runs

Written 22 Dec 2026, before any E1, E2 or E3 run. The runs answer the questions the
reviewers of the October manuscript asked; nothing below changes after the data arrive.
Code: `campaign3.py`, `controller3.py`, `tenant3.py`, `calib3.py`, `predict_e1.py`,
`analyze3.py` in this folder. Platform: the same Raspberry Pi 5 (2 GB), governor
`performance`, three single-threaded ONNX Runtime tenants (MobileNetV2, ResNet-18,
SqueezeNet), cgroup v2 `cpu.max` duty enforcement, 180 s runs. Environment in `ENV.txt`.

## Protocol for every run

- Recalibrated first (E0): idle and soak temperatures, slope, duty curves. Caps are 60%
  (primary) and 35% (tight) of the idle-to-soak band, as in September.
- Start-temperature gate: a run starts only when the SoC reads at most idle + 2 C (wait up
  to 20 min). Start temperature and wait time are logged; a run that started hot says so.
- Each block re-runs its own baselines in the same session. Run order is shuffled within
  each replication with a fixed seed; a MATCHED run always follows the CONVEX run it replays.
- 4 replications per cell. One run at a time on the board.

## E1: does per-tenant allocation help when the optimal shares differ?

- Arms: CONVEX with a demand-capped utility (each tenant's rate capped at
  arrival rate / 0.8, so it is offered utilization 0.8), MATCHED (equal split of the
  CONVEX run's aggregate duty trace), ADMISSION (equal split of the law-plus-feedback
  budget), EQUAL (no caps).
- Profiles: chosen by the rule in `predict_e1.py` from the equilibrium budget X* measured
  just before E1 (probe block P at the tight cap; E3 admission runs at high and extreme
  load at the primary cap). Profile A maximizes the predicted CONVEX minus equal-split
  goodput gap among demand profiles that make the cap bind (total demand at least 1.07 X*);
  profile B is the best such profile with a different model in the heaviest role.
  The chosen profiles, X*, the predicted duties and the predicted goodputs are written to
  `e1_profiles.json` with a SHA-256 of `predict_e1.py` before the first E1 run.
- Prediction: in both profiles and at both caps, CONVEX tight-SLA goodput exceeds MATCHED
  and ADMISSION by more than the max-min spread of the MATCHED replications; MATCHED and
  ADMISSION tie within that spread. If the rule finds no separating profile at a cap (the
  predicted gap is zero), the prediction for that cap is a tie.
- Either outcome is reported. A CONVEX win where none is predicted, or no win where one is,
  counts against the predictor.

## E2: what does integral feedback do?

- ADMISSION split, hetero mix, Poisson, primary cap, medium and high load.
  Seed budget {law, 1.3 x law} x integral gain {0.05, 0}.
- Predictions: with gain 0.05 both seeds converge to the same late budget (within 0.15
  core-units) and the same cap adherence; with gain 0 the 1.3 x seed runs above the cap
  for most of the run at high load (cap exceedance fraction above 0.5), while the law seed
  stays near the cap. If the seed does not matter with gain 0, the
  claim that feedback does the work is withdrawn.

## E3: request shedding versus duty throttling under the same cap

- Arms: SHED (no `cpu.max`; the same law-plus-feedback budget becomes a per-tenant admitted
  request rate through a token bucket; excess requests are rejected at arrival), ADMISSION
  (duty split), EQUAL (no caps). Hetero mix, Poisson, primary cap, medium, high and extreme
  load. PMIC rail power sampled at about 10 Hz.
- Predictions: at high and extreme load SHED keeps the served-request p99 within the tight
  SLA for most served requests while ADMISSION's queues grow (p99 in seconds); SHED holds
  the cap about as well as ADMISSION (mean temperature within 0.5 C of the cap); SHED's
  violations are rejections, not late completions. If SHED does not hold the cap, the
  practitioner rule is reported with that caveat.

## Addendum, 23 Dec 2026, before any E4 run: E4, why E1 came out as it did

E1's pre-registered prediction failed: CONVEX beat MATCHED in all four cells but by less than the MATCHED
spread, and ADMISSION beat CONVEX in all four. Per tenant, CONVEX lost most on the lightest tenant, which it
held at its demand-sized duty (about 0.12). Hypothesis: with the default 100 ms `cpu.max` period, a small
quota makes each request wait for whole periods, so a demand-sized share meets throughput but not the latency
SLA. E4 tests it: E1's primary-cap profiles A and B, arms CONVEX (demand utility), MATCHED, ADMISSION, with
`cpu.max` period 100 ms versus 10 ms, 4 reps (48 runs; quota floor max(1 ms, period/20)).
Predictions: at 10 ms the lightest tenant's tight-SLA goodput under CONVEX rises to within 20% of its offered
rate, and CONVEX's total goodput moves to at least ADMISSION's in profile A; at 100 ms E1 replicates. If the
10 ms period does not change the light tenant's goodput, the quantization explanation is withdrawn.

## Addendum, 23 Dec 2026, before any E5 to E8 run

Queued to run after E4, in the order E7, E6, E8, E5, same protocol (gate, shuffled order, one run at a time).

- **E7, per-tenant allocation enforced by shedding (16 runs).** E1's primary-cap profiles A and B; SHEDCONVEX
  (the demand-utility convex split of the same law-plus-feedback budget, turned into per-tenant admitted
  request rates; no `cpu.max` quota) versus SHED (equal split, as in E3); 4 reps. Prediction: with no quota
  quantization, SHEDCONVEX's tight-SLA goodput exceeds SHED's in both profiles by more than SHED's max-min
  spread, because the light and medium tenants are admitted in full and only the heaviest is shed. If it does
  not, per-tenant allocation adds nothing even without quantization, and the paper says so.
- **E6, generality of shedding over throttling (48 runs).** Homogeneous mix (3x MobileNetV2), Poisson, primary
  cap, medium/high/extreme, SHED vs ADMISSION, 3 reps; heterogeneous on-off arrivals, medium/high, SHED vs
  ADMISSION, 3 reps; tight cap, heterogeneous Poisson, high/extreme, SHED vs ADMISSION vs EQUAL, 3 reps.
  Prediction: wherever the cap binds, SHED's tight-SLA goodput exceeds ADMISSION's and its served p99 stays
  under 1 s, with mean temperature within 0.5 C of ADMISSION's; under on-off arrivals at medium load, where
  the cap may not bind, the two tie.
- **E8, horizon (6 runs).** Heterogeneous Poisson, high load, primary cap, 600 s instead of 180 s; SHED,
  ADMISSION, EQUAL, 2 reps, PMIC power on. Prediction: ADMISSION's p99 at 600 s is at least twice its 180 s
  value (an unstable queue keeps growing, so the 180 s tails were lower bounds), while SHED's p99 stays
  within 25% of its 180 s value.
- **E5, E1 at a 10 ms period (48 runs).** E1's profiles at both caps; CONVEX, MATCHED, ADMISSION; 4 reps.
  Prediction: as E4's 10 ms arm (whatever E4 shows, E5 tests it at the tight cap as well).

## Addendum, 23 Dec 2026 22:00 UTC, before any E9 run

Verdicts so far (details in RESULTS once all blocks finish): E4's prediction failed (a 10 ms period did not
rescue the lightest tenant under CONVEX: 0.9 req/s at 10 ms vs 1.4 at 100 ms of 2.9 offered), so the quota
quantization explanation is withdrawn. E7's prediction failed (SHEDCONVEX 17.9 vs SHED 18.0 req/s in profile A,
12.0 vs 12.8 in B). E6 and E8 mostly confirmed (details later).

New explanation, formed after seeing E4 and E7 and therefore tested here rather than claimed: duty throttling
to share x stretches every request's service time by about 1/x regardless of the period, so a latency SLA of
k times the solo service time needs x >= 1/k (0.4 for the tight SLA, k = 2.5) whatever the arrival rate. A
demand-sized share (about 0.13 for the light tenant) meets throughput and misses latency.

**E9 (24 runs).** E1's primary-cap profiles A and B; CONVEX (demand utility) with a per-tenant duty floor of
0.4, MATCHED (replay of that run), ADMISSION; 4 reps. Predictions: (1) the lightest tenant's tight-SLA goodput
under CONVEX-with-floor reaches at least 80% of its offered rate (it was 1.4 of 2.9 without the floor);
(2) CONVEX-with-floor total goodput is within ADMISSION's max-min spread, not above it, because the floor
takes budget the medium tenant needed. If (1) fails, the 1/x explanation is withdrawn as well.

## Addendum, 24 Dec 2026, before any Block F or G run

Correction to the summary line of the previous addendum: E6's criterion "served p99 under 1 s" failed in all
six homogeneous SHED runs at high and extreme load (p99 2.5 to 29.7 s), and E8's criterion "SHED p99 within 25%
of its 180 s value" failed in one of the two 600 s runs (0.95 s against about 0.41 s). Final verdicts for E1 to
E9 are reported in RESULTS with the data.

**Why Block F.** In E3 the throttled arm (ADMISSION, renamed SPLIT-DUTY below) feeds a 500-deep FIFO with no
deadline, and at high and extreme load the uncapped system is itself overloaded. The E3 contrast therefore
mixes three things: the thermal cap, the queue discipline, and the actuator (a CPU quota stretches each
request; a rejection removes it). Block F separates them.

**Harness changes for F and G** (`campaign3f.py`, `controller3f.py`, `tenant3f.py`, `gen3f.py`; E1 to E9 code
unchanged). The Poisson arrival schedule is precomputed from the seed (same seeds as E3) in a separate
generator process per tenant that stays outside the throttled cgroup and pipes scheduled arrival times to the
tenant; latency is measured from the scheduled time. In E1 to E9 the generator thread ran inside the tenant
process, so throttling delayed it. The controller logs fan tachometer, fan PWM, fan cooling state and RP1 die
temperature each second (the board has no ambient sensor). PMIC power is sampled in every F and G run.
Analysis: `analyze3w.py`, which counts completions in [20, 180) s after tenant start for 180 s runs (the
controlled window) and divides by 160 s; it is applied to all blocks.

**Block F (72 runs).** Heterogeneous mix, Poisson. Cells: (a) tight cap (50.7 C), medium load (0.5 of solo
rate), where uncapped queues are stable and the cap binds (uncapped mean temperature about 54.7 C in E3);
(b) primary cap (53.9 C), medium load; (c) primary cap, high load (0.7), overload context. Arms:
- UNCAPPED: no cap.
- SPLIT-DUTY: the E3 ADMISSION arm, equal split of the law-plus-feedback budget as `cpu.max` quotas.
- SPLIT-DUTY+DROP: SPLIT-DUTY, plus a request whose wait already exceeds (k - 1) x the tenant's solo median
  service time when it reaches the head of the queue is dropped unserved (k = 2.5).
- SHED: the E3 SHED arm, same budget as token-bucket admitted rates mu_i(X/n), no quota.
- SHED-NOCAP: token buckets at fixed rates, 0.9 x measured co-located capacity (19.87, 5.11 and 21.92 req/s
  for MobileNetV2, ResNet-18 and SqueezeNet: mean completions per second over the four E3 uncapped runs at
  extreme load, per-tenant completions / 165 s), so 17.88, 4.60 and 19.73 req/s; no thermal loop.
- DVFS: no quota, no shedding; the same integral loop acts on the frequency ceiling (`scaling_max_freq`, one
  policy for all four cores) over 1.5 to 2.4 GHz: f += 40 MHz per C per second (the 0.05 core-units per C gain
  per tenant share, scaled to 2.4 GHz), seeded at 2.4 GHz x min(1, X_seed/n) clipped to [1.5, 2.4] GHz,
  written rounded down to 100 MHz. If the frequency ceiling cannot be set (preflight or 30 s dry run), DVFS is
  dropped and reported as not run.
4 replications, order shuffled within each replication (seed 10), start-temperature gate as before.

Decomposition reported per cell: SHED-NOCAP minus SHED (cost of the cap), SPLIT-DUTY+DROP minus SPLIT-DUTY
(cost of the unbounded queue), SHED minus SPLIT-DUTY+DROP (residual cost of the actuator).

Predictions (tight-SLA goodput unless stated; "spread" = max minus min over replications):
- F1. In cell (a), SHED exceeds SPLIT-DUTY+DROP by more than SPLIT-DUTY+DROP's spread, and the two mean
  temperatures are within 0.5 C. If not, the paper claims no enforcement effect beyond queue discipline.
- F2. In every cell, SPLIT-DUTY+DROP is at least SPLIT-DUTY.
- F3. In cell (c), SHED-NOCAP exceeds SHED and runs more than 0.5 C above the cap on average. In cells (a)
  and (b), SHED-NOCAP sheds under 2% of arrivals and lies within UNCAPPED's spread.
- F4. DVFS is at least SPLIT-DUTY in every cell and below SHED in cells (a) and (c). No prediction for DVFS
  against SHED in cell (b).
- F5. Under the external generator, realized arrival rates of SPLIT-DUTY and SHED agree within 0.5% on common
  seeds, and in cell (c) SHED and SPLIT-DUTY goodputs are within 15% of their E3 high-load means.

**Block G (12 runs), delay-based shedding.** Homogeneous mix (3x MobileNetV2), primary cap, high and extreme
load; SHED versus SHED-QD (SHED plus: reject an arrival when (queue length + 1) x the running mean service
time exceeds k x solo median); 3 replications, seed 12. Prediction G1: SHED-QD's served p99 is under 1 s in all
six runs and its goodput is at least SHED's in both cells.

Queue: after E9, as `e9_chain_F.sh` on the Pi (dry run, then F, then G, one run at a time).

## Harness-fix note, 24 Dec 2026 (not a design change)

During E9, the two REPLAY (MATCHED) runs of replication 1, `E9_profA_poisson_custom_matched_r1` and
`E9_profB_poisson_custom_matched_r1`, failed before starting: `campaign3.py` looks for the replayed run as
`..._convex_r1`, but E9 names its CONVEX run `..._convex_floor40_r1`, so the replay file was not found.
Symlinks under the expected names now point at the E9 CONVEX runs, so replications 2 to 4 run as designed.
The two failed runs are rerun unchanged, after the last E9 run and before Block F (`e9_chain_rerun.sh`).
The design, the predictions and the analysis are unchanged; analysis skips the symlinked directories so no
run is counted twice. If the rerun does not complete, E9's REPLAY arm is reported with three replications.

## Addendum, 25 Dec 2026, before any Block H run: DVFS with a deadline drop

**Why.** In Block F a frequency ceiling (DVFS) completed every offered request at the tight cap but met the
tight SLA for only 12.7 req/s, against 24.4 for SHED, and a deadline drop recovered most of SPLIT-DUTY's
loss. DVFS combined with the same deadline drop was not run. Block H runs it.

**Block H (16 runs).** Heterogeneous mix, Poisson, the Block F harness (external generator, fan logging,
PMIC power), Block F cells (a) tight cap, medium load and (c) primary cap, high load. Arms: DVFSDROP (the
Block F DVFS loop on the frequency ceiling plus the SPLIT-DUTY+DROP rule: a request whose wait exceeds
(k - 1) solo medians at the head of the queue is dropped, k = 2.5) and SHED (same-session comparator). Same
arrival seeds and replications as Block F (4 per cell), order shuffled within each replication (seed 13),
start-temperature gate as before, one run at a time, holding `~/PI_HEAVY.lock`. Code: `campaign3f.py
--blocks H`.

**Model predictions, recorded before any run** (`model_dec.py` rules applied to the Block F DVFS runs'
frequency traces with the drop rule, work from the same-seed UNCAPPED runs; tight-SLA goodput, req/s):
cell (a) per replication 21.05, 21.58, 21.83, 19.51, mean 20.99; cell (c) 16.71, 15.21, 15.41, 15.02, mean
15.59. Block F SHED means for reference: 24.4 in (a), 27.2 in (c).

**Predictions** (tight-SLA goodput, cell means over 4 runs, same-session SHED as comparator):
- H1. In cell (a), DVFSDROP's goodput is below SHED's.
- H2. In cell (c), DVFSDROP's goodput is below SHED's.
- H3. In both cells DVFSDROP completes more requests per second than SHED, with mean temperatures within
  0.5 C of each other.
- H4. The model's cell-mean prediction for DVFSDROP is within 3 req/s of the measured mean in each cell.
If H1 fails (DVFSDROP at least SHED in cell (a)), the paper's guidance for a stable, binding cell changes from
"reject or drop" to "lower the clock and drop late requests" wherever the clock can be lowered. Every
outcome is reported.

## Note, 25 Dec 2026, after Block H: timing record and log completeness

**Timing.** The Block H addendum (commit `fd8ca19`) reached the public repository at 2026-12-25 02:48:53
UTC by GitHub's server-side push event; the commit's own date (02:48:18 UTC) is not used. The Pi runner
took `~/PI_HEAVY.lock` at 02:50:23 UTC, the campaign log records "H: 16 runs" at 02:50:24 UTC, and the
first run's `config.json` start time is 02:50:24 UTC. The addendum was public 91 s before the first Block H
run started.

**Completeness.** Another job left the Pi's disk nearly full from about 00:20 to 03:20 UTC, which covers the
first ten Block H runs (started 02:50:24 to 03:20:26 UTC). Every Block H run directory was checked with
`h_complete.py`: `_DONE` present; no zero-length data file; `controller.csv` with at least 181 rows, a
complete last row and last time at least 179 s; `power.csv` spanning at least 180 s; every latency file
newline-terminated with a well-formed last row at 175 s or later; the generator wrote every scheduled
arrival and the tenant received every one (written = scheduled = arrived); served rows plus dropped, shed
and expired requests within one 500-request queue of arrivals. All 16 runs passed and none was rerun. The
same check passes on all 84 Block F and G runs. Goodput, completed rate and mean temperature recomputed
directly from the raw logs agree with `analyze3w.py`.

**Outcome.** H1 to H4 failed (`results/VERDICTS.md`). As registered, the guidance for a binding cap
changes to "lower the clock and drop late requests" wherever the clock can be lowered.

## Note, 25 Dec 2026, after the fourth review: guidance adopted for Block H

The Block H addendum registered a full change of guidance for a stable, binding cell, to "lower the clock
and drop late requests", if H1 failed. H1 failed on the full-window means, but from 60 s the paired
differences between DVFS+DROP and SHED have intervals that include zero, and the ranking reverses at SLA
multipliers of 2 or below. The manuscript therefore adopts a weaker form: near k = 2.5, and where the clock
can be lowered, a frequency ceiling with a deadline drop is at least as good a choice as rejection. The
registered text above is unchanged.

## Note, 25 Dec 2026, before any Block HR run: Block H rerun under a verified performance governor

**Why.** Every December block assumed the `performance` cpufreq governor, and in E1 to G the logged
clock confirms it: every non-DVFS run sat at 2400 MHz in every second of its controlled window, and
every DVFS run's clock equalled its ceiling. Block H did not. Another job had left a scaling governor
in place, and `campaign3f.py` neither set nor checked the governor. In the Block H logs the SHED runs
averaged 2189 to 2358 MHz, below 2350 MHz in 6 to 33 percent of seconds, and the DVFSDROP runs ran
below their ceiling by more than 50 MHz in 10 to 18 percent of seconds. All 16 Block H runs are
affected; no other block is.

**Block HR (16 runs).** The Block H design unchanged: heterogeneous mix, Poisson, cells (a) tight cap,
medium load and (c) primary cap, high load; arms DVFSDROP and SHED; replications 1 to 4 with arrival
seeds 100 x rep + tenant; order shuffled within each replication with seed 13; start-temperature gate;
one run at a time under `~/PI_HEAVY.lock`. Code: `campaign3hr.py`, launched by `run_blockhr.sh`.
Added checks: before each run the governor of every cpufreq policy is set to `performance` and read
back; governor, current frequency and ceiling are logged each second (`governor.csv`) and read back
after the run; SHED must hold 2400 MHz in every controlled second and DVFSDROP's clock must equal its
ceiling within 50 MHz in at least 98 percent of them. Any failure leaves the run without `_DONE`,
writes `ABORT` and stops the block. The original governor is restored at the end.

**Analysis.** As for Block H: `analyze3w.py` windows (20 to 180 s, and from 60 s), tight-SLA goodput
(k = 2.5) unless stated, differences paired by replication (common arrival seeds), Student-t intervals,
non-inferiority as a one-sided paired t-test with a margin of 10 percent of SHED's mean goodput.

**Predictions, written before any Block HR data.**
- R1 (harness). Every HR run passes the governor and clock checks; no ABORT.
- R2. Cell (a), from 60 s: DVFSDROP is non-inferior to SHED (p < 0.05, margin 10 percent of SHED).
- R3. Cell (c), from 60 s: the same non-inferiority holds.
- R4. At k = 2, from 60 s, SHED's mean goodput exceeds DVFSDROP's in both cells.
- R5. SHED's completed rate from 60 s is at least its Block H value in both cells (27.4 req/s in (a),
  33.6 in (c)), since its clock can only be higher.
- R6. Each arm's tight-SLA goodput from 60 s is within 10 percent of its Block H cell mean (DVFSDROP
  26.5 and 29.4 req/s, SHED 24.4 and 27.9, in (a) and (c)).
- No criterion: the first-minute SHED backlog in cell (c), which depends on the start temperature.

**Use.** If R1 to R4 hold, the paper keeps its Block H conclusions and reports HR as the governor-
verified replication. If R2, R3 or R4 fails, the paper reports HR as the governing result for the
frequency-ceiling-with-drop guidance and states which Block H claim did not replicate. Block H stays
in the record either way, labelled as run under a scaling governor.

## Note, 26 Dec 2026, after Block HR: outcome

The Block HR note above was public at 2026-12-26 01:49:25 UTC (merge commit `5936068`); the first HR run
started at 02:34:06 UTC and the block ended at 03:29:18 UTC. All 16 runs completed in the registered
order, every run passed the governor and clock checks, and no run was excluded. Scored as registered:
R1 confirmed; R2 confirmed (cell (a), difference +2.4 req/s, p = 0.0001); R3 confirmed (cell (c),
difference -1.0 req/s, p = 0.018); R4 confirmed (k = 2: SHED 20.5 vs 19.1 and 25.1 vs 19.1 req/s);
R5 failed (SHED completed 23.0 and 31.0 req/s from 60 s, against 27.4 and 33.6 in Block H); R6
confirmed. Under the use rule, the paper keeps its Block H conclusions and reports Block HR as the
governor-verified replication. Logs: `results/logs_HR.tgz` (sha256
4ea99c35d8e0d94a8b3281083cb5d6a75e58cae87de1a6977553339937020e12).
