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
