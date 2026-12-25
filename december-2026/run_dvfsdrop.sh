#!/bin/bash
# Block H (PREREG.md addendum of 25 Dec 2026): DVFS + deadline drop and SHED, cells (a) and (c), 16 runs.
# Launch: setsid nohup bash ~/dvfsdrop/run_dvfsdrop.sh > ~/dvfsdrop/run.out 2>&1 < /dev/null &
# Takes ~/PI_HEAVY.lock (blocking), then waits for an idle board, runs the block one run at a time,
# analyzes, packs the logs and always writes ~/thermal3/DVFSDROP_DONE and releases the lock.
set -u
T3=/home/manu/thermal3; D=/home/manu/dvfsdrop; LOG=$D/run.log
MAXF=/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq
say() { echo "[$(date -u +%FT%TZ)] $*" >> "$LOG"; }
finish() { echo 2400000 | sudo -n tee $MAXF > /dev/null; date -u +%FT%TZ > $T3/DVFSDROP_DONE; say "DVFSDROP_DONE written"; }
trap finish EXIT
trap 'say "signal"; exit 1' TERM INT HUP
mkdir -p $D; rm -f $T3/DVFSDROP_DONE
say "armed pid $$"
exec 9> /home/manu/PI_HEAVY.lock
flock 9
say "PI_HEAVY.lock held"
busy() {
  ps -eo pid,args | grep -v grep | awk -v me=$$ '$1 != me' | \
    grep -E "campaign3f?\.py|tenant3f?\.py|llama-|stress-ng|bench\.py|x_pi\.py|p_validity|p_policy|p12r_pi|p14r\.py|run_cell\.py|perf stat" | grep -q .
}
n=0
until ! busy && awk '{exit !($1 < 0.6)}' /proc/loadavg && [ "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)" -ge 900 ]; do
  n=$((n+1)); [ $n -eq 1 ] && say "waiting for an idle board"; sleep 60
done
say "board idle: $(free -m | awk 'NR==2{print "avail_mb="$7}') load=$(cut -d' ' -f1 /proc/loadavg)"
cd $T3 && python3 campaign3f.py --blocks H > $D/H.out 2>&1
say "campaign3f exit $?"
nice -n 10 python3 $T3/analyze3w.py --root $T3 --out $T3/all_results3w.json >> "$LOG" 2>&1
tar czf $D/logs_H.tgz -C $T3 $(cd $T3 && ls -d logs/H_* 2>/dev/null) CAMPAIGN.log >> "$LOG" 2>&1
say "packed logs_H.tgz"
exit 0
