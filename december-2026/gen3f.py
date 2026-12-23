#!/usr/bin/env python3
"""Open-loop arrival generator for Block F (December 2026), outside the tenant cgroup.

In E1 to E9 the Poisson arrival thread lived inside the tenant process, so cgroup
throttling also delayed the generator and arrivals were stamped after a delayed sleep
returned (coordinated omission). Block F moves the generator into its own process,
left in the campaign's (unthrottled) cgroup. The full arrival schedule is drawn up
front from the seed as absolute times t0 + cumulative exponential gaps; the generator
sleeps until each scheduled time and writes one line "<seq>,<t_sched>" to stdout,
which the campaign connects to the tenant's stdin. The tenant computes latency from
t_sched, so a throttled reader cannot shorten the measured latency.

Writes <out>.gen with the schedule size and the generator's own lateness (write time
minus scheduled time), so the realized open-loop rate can be checked per run.
"""
import argparse, sys, time

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rate", type=float, required=True, help="mean arrival rate, req/s")
    ap.add_argument("--t0", type=float, required=True, help="absolute start time (time.time())")
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True, help="path prefix for the .gen summary")
    a = ap.parse_args()

    rng = np.random.default_rng(a.seed)
    n_max = int(a.rate * a.duration * 1.5 + 100)
    gaps = rng.exponential(1.0 / max(a.rate, 0.1), size=n_max)
    sched = a.t0 + np.cumsum(gaps)
    sched = sched[sched < a.t0 + a.duration]

    late = np.empty(len(sched))
    out = sys.stdout
    for k, ts in enumerate(sched):
        now = time.time()
        if ts > now:
            time.sleep(ts - now)
        try:
            out.write(f"{k},{ts:.6f}\n")
            out.flush()
        except BrokenPipeError:
            late = late[:k]
            break
        late[k] = time.time() - ts
    with open(a.out + ".gen", "w") as f:
        f.write(f"scheduled={len(sched)}\n")
        f.write(f"written={len(late)}\n")
        if len(late):
            f.write(f"late_ms_mean={late.mean() * 1000:.3f}\n")
            f.write(f"late_ms_p99={np.percentile(late, 99) * 1000:.3f}\n")
            f.write(f"late_ms_max={late.max() * 1000:.3f}\n")


if __name__ == "__main__":
    main()
