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
