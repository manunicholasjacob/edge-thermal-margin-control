#!/usr/bin/env python3
"""Real-inference tenant for Block F (December 2026). Derived from tenant3.py.

Differences from tenant3.py:
  - arrivals come from an external generator (gen3f.py) on stdin, one line
    "<seq>,<t_sched>" per request; the generator runs outside the tenant's cgroup.
    Latency is completion minus the SCHEDULED arrival time, so throttling the tenant
    cannot delay the clock that measures it.
  - --deadline-drop-ms D (SPLIT-DUTY+DROP): a request popped from the queue after it
    has already waited more than D ms since its scheduled arrival is dropped unserved
    and counted as expired (it could not meet the SLA anyway).
  - --qd-limit-ms L (SHED-QD, Block G): delay-based admission. An arrival is rejected
    (counted as shed) when (queue length + 1) x the running mean service time exceeds L.
  - --shed-rate-file works as in tenant3.py (token bucket, burst of one second), with
    the bucket clock taken from the scheduled arrival times.
  - --fake-service-ms S replaces inference by a sleep, for harness tests off the Pi.
Every lost request (queue overflow, expired, shed) counts as an SLA violation in analysis;
expired requests are written to the .meta file both as expired= and inside dropped=.
"""
import argparse, collections, csv, os, signal, sys, threading, time

import numpy as np


def build_session(model_path):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    so.inter_op_num_threads = 1
    sess = ort.InferenceSession(model_path, so, providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    shape = [d if isinstance(d, int) else 1 for d in inp.shape]
    x = np.random.randn(*shape).astype(np.float32)
    return sess, inp.name, x


running = True


def stop(_sig, _frm):
    global running
    running = False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--fake-service-ms", type=float)
    ap.add_argument("--tenant-id", required=True)
    ap.add_argument("--t0", type=float, required=True)
    ap.add_argument("--duration", type=float, default=185.0)
    ap.add_argument("--warmup-s", type=float, default=20.0)
    ap.add_argument("--queue-cap", type=int, default=500)
    ap.add_argument("--shed-rate-file")
    ap.add_argument("--deadline-drop-ms", type=float)
    ap.add_argument("--qd-limit-ms", type=float)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if args.fake_service_ms is None:
        sess, iname, x = build_session(args.model)
        for _ in range(3):
            sess.run(None, {iname: x})
        infer = lambda: sess.run(None, {iname: x})
    else:
        infer = lambda: time.sleep(args.fake_service_ms / 1000.0)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    q = collections.deque()
    lock = threading.Lock()
    cnt = {"dropped": 0, "expired": 0, "shed": 0, "arrived": 0}
    lag = []                      # receive time minus scheduled time, seconds
    svc = {"ewma": None}
    bucket = {"tokens": 1.0, "rate": None, "last": None, "read_at": 0.0}

    def bucket_ok(ts):
        if not args.shed_rate_file:
            return True
        now = time.time()
        if now - bucket["read_at"] >= 0.25:
            try:
                bucket["rate"] = float(open(args.shed_rate_file).read().strip())
            except (OSError, ValueError):
                pass
            bucket["read_at"] = now
        rate = bucket["rate"]
        if rate is None:          # controller not started yet: admit
            bucket["last"] = ts
            return True
        if bucket["last"] is None:
            bucket["last"] = ts
        bucket["tokens"] = min(max(rate, 1.0), bucket["tokens"] + rate * max(ts - bucket["last"], 0.0))
        bucket["last"] = max(bucket["last"], ts)
        if bucket["tokens"] >= 1.0:
            bucket["tokens"] -= 1.0
            return True
        return False

    def qd_ok(depth):
        if args.qd_limit_ms is None or svc["ewma"] is None:
            return True
        return (depth + 1) * svc["ewma"] <= args.qd_limit_ms / 1000.0

    t0 = args.t0
    end_at = t0 + args.duration

    def reader():
        for line in sys.stdin:
            try:
                ts = float(line.strip().split(",")[1])
            except (IndexError, ValueError):
                continue
            lag.append(time.time() - ts)
            cnt["arrived"] += 1
            if not bucket_ok(ts):
                cnt["shed"] += 1
                continue
            with lock:
                depth = len(q)
                if not qd_ok(depth):
                    cnt["shed"] += 1
                elif depth < args.queue_cap:
                    q.append(ts)
                else:
                    cnt["dropped"] += 1

    rt = threading.Thread(target=reader, daemon=True)
    rt.start()

    now = time.time()
    if now < t0:
        time.sleep(t0 - now)
    with open(args.output, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "tenant", "latency_ms", "service_ms", "qdepth", "warmup"])
        while running and time.time() < end_at:
            with lock:
                arrival = q.popleft() if q else None
            if arrival is None:
                time.sleep(0.002)
                continue
            if args.deadline_drop_ms is not None and \
                    (time.time() - arrival) * 1000.0 > args.deadline_drop_ms:
                cnt["expired"] += 1
                continue
            start = time.time()
            infer()
            done = time.time()
            s = done - start
            svc["ewma"] = s if svc["ewma"] is None else 0.9 * svc["ewma"] + 0.1 * s
            with lock:
                depth = len(q)
            warm = 1 if (done - t0) < args.warmup_s else 0
            w.writerow([f"{done - t0:.3f}", args.tenant_id,
                        f"{(done - arrival) * 1000:.3f}",
                        f"{s * 1000:.3f}", depth, warm])
        f.flush()

    lg = np.array(lag) if lag else np.zeros(1)
    with open(args.output + ".meta", "w") as f:
        f.write(f"dropped={cnt['dropped'] + cnt['expired']}\n")
        f.write(f"shed={cnt['shed']}\n")
        f.write(f"arrived={cnt['arrived']}\n")
        f.write(f"expired={cnt['expired']}\n")
        f.write(f"overflow={cnt['dropped']}\n")
        f.write(f"recv_lag_ms_mean={lg.mean() * 1000:.3f}\n")
        f.write(f"recv_lag_ms_p99={np.percentile(lg, 99) * 1000:.3f}\n")
    os._exit(0)   # the reader thread may still block on stdin


if __name__ == "__main__":
    main()
