#!/bin/bash
# P1 Block F and G chain (pre-registered in PREREG.md, addendum of 24 Dec 2026).
# Launch once, detached:
#   setsid nohup bash /home/manu/thermal3/e9_chain_F.sh > /home/manu/thermal3/e9_chain_F.out 2>&1 < /dev/null &
# 1. waits until no campaign3.py and no plain e9_chain.sh process remains (E5, then E9)
# 2. runs analyze3.py on E1 to E9 and packs the logs for the laptop
# 3. waits for an idle board (no other benchmark process, MemAvailable >= 900 MB)
# 4. dry run: one 30 s run per arm (logs_dryF); aborts F/G if a non-DVFS arm fails,
#    drops DVFS alone if only DVFS fails
# 5. Block F (72 runs) and Block G (12 runs) via campaign3f.py: gate, shuffled order,
#    one run at a time
# 6. analyze3.py and analyze3w.py, packs the F/G logs
# 7. always: restores the 2.4 GHz frequency ceiling and writes ~/thermal3/RELEASED
set -u
T3=/home/manu/thermal3
LOG=$T3/e9_chain_F.log
MAXF=/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq
say() { echo "[$(date -u +%FT%TZ)] $*" >> "$LOG"; }
restore() { echo 2400000 | sudo -n tee $MAXF > /dev/null; }
finish() { restore; date -u +%FT%TZ > $T3/RELEASED; say "RELEASED written"; }
trap finish EXIT
trap 'say "signal received"; exit 1' TERM INT HUP
cd $T3 || exit 1
rm -f $T3/RELEASED
say "armed pid $$"

while pgrep -f "campaign3\.py" > /dev/null || pgrep -f "/e9_chain\.sh|\./e9_chain\.sh" > /dev/null; do
  sleep 60
done
say "E5/E9 campaign and plain e9_chain.sh gone"
sleep 60

say "analyze3.py on E1-E9"
nice -n 10 python3 analyze3.py >> "$LOG" 2>&1
nice -n 10 python3 analyze3w.py >> "$LOG" 2>&1
nice -n 19 tar czf $T3/logs_E1E9.tgz -C $T3 logs calib.json e1_profiles.json all_results3.json all_results3w.json CAMPAIGN.log >> "$LOG" 2>&1
say "packed logs_E1E9.tgz ($(du -h $T3/logs_E1E9.tgz | cut -f1))"

heavy() {
  ps -eo pid,args | grep -v grep | awk -v me=$$ '$1 != me' | \
    grep -E "campaign3\.py|tenant3\.py|llama-|stress-ng|bench\.py|x_pi\.py|p_validity|p_policy|stages[0-9]*\.py" | grep -q .
}
memok() { [ "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)" -ge 900 ]; }
n=0
until ! heavy && memok; do
  n=$((n+1)); [ $n -eq 1 ] && say "waiting for an idle board: $(free -m | awk 'NR==2{print "avail_mb="$7}')"
  sleep 120
done
say "board idle: $(free -m | awk 'NR==2{print "avail_mb="$7}') load=$(cut -d' ' -f1 /proc/loadavg)"

say "dry run"
python3 campaign3f.py --dry > $T3/dryF.out 2>&1
DRY=$(cat $T3/dryF.result 2>/dev/null || echo "FAIL nofile")
say "dry result: $DRY"
EXTRA=""
case "$DRY" in
  ok) ;;
  "FAIL DVFS") EXTRA="--no-dvfs"; say "DVFS dry run failed: running F without DVFS" ;;
  *) say "dry run failed outside DVFS: F and G not run"; exit 1 ;;
esac
sleep 120

say "Blocks F,G start"
python3 campaign3f.py --blocks F,G $EXTRA > $T3/F.out 2>&1
say "campaign3f exit $?"
restore

nice -n 10 python3 analyze3.py >> "$LOG" 2>&1
nice -n 10 python3 analyze3w.py >> "$LOG" 2>&1
nice -n 19 tar czf $T3/logs_FG.tgz -C $T3 $(cd $T3 && ls -d logs/F_* logs/G_* 2>/dev/null) logs_dryF all_results3.json all_results3w.json CAMPAIGN.log >> "$LOG" 2>&1
say "packed logs_FG.tgz"
exit 0
