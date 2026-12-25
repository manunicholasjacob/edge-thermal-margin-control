#!/bin/bash
# Block HR (PREREG.md note of 25 Dec 2026): Block H rerun under a verified performance governor, 16 runs.
# Stage:  ~/blockhr holds frozen copies of campaign3hr.py, gen3f.py, tenant3f.py, controller3f.py,
#         analyze3w.py and calib.json.
# Launch (does nothing until ~/blockhr/GO exists):
#   setsid nohup bash ~/blockhr/run_blockhr.sh > ~/blockhr/run.out 2>&1 < /dev/null &
# Order of gates: GO file, then the P15 chain (p15x/chain.sh) has exited, then ~/PI_HEAVY.lock (flock,
# blocking), then an idle board. The original governor is read after the lock and restored at the end,
# with the frequency ceiling back at 2.4 GHz. Always writes ~/blockhr/HR_DONE.
set -u
D=/home/manu/blockhr; LOG=$D/run.log
POL=/sys/devices/system/cpu/cpufreq
MAXF=$POL/policy0/scaling_max_freq
say() { echo "[$(date -u +%FT%TZ)] $*" >> "$LOG"; }
ORIG_GOV=""
finish() {
  echo 2400000 | sudo -n tee $MAXF > /dev/null
  if [ -n "$ORIG_GOV" ]; then
    for g in $POL/policy*/scaling_governor; do echo "$ORIG_GOV" | sudo -n tee "$g" > /dev/null; done
    say "governor restored to $ORIG_GOV (now $(cat $POL/policy0/scaling_governor))"
  fi
  date -u +%FT%TZ > $D/HR_DONE; say "HR_DONE written"
}
trap 'say "signal"; exit 1' TERM INT HUP
rm -f $D/HR_DONE
say "armed pid $$; waiting for $D/GO"
until [ -e $D/GO ]; do sleep 60; done
say "GO found"
n=0
while pgrep -f "p15x/chain.sh" > /dev/null; do
  n=$((n+1)); [ $n -eq 1 ] && say "waiting for the P15 chain to finish"; sleep 120
done
say "P15 chain not running"
exec 9> /home/manu/PI_HEAVY.lock
flock 9
trap finish EXIT
ORIG_GOV=$(cat $POL/policy0/scaling_governor)
say "PI_HEAVY.lock held; original governor $ORIG_GOV"
busy() {
  ps -eo pid,args | grep -v grep | awk -v me=$$ '$1 != me' | \
    grep -E "campaign3[a-z]*\.py|tenant3f?\.py|llama-|stress-ng|bench\.py|x_pi\.py|p_validity|p_policy|p12r_pi|p14r\.py|run_cell\.py|perf stat" | grep -q .
}
n=0
until ! busy && awk '{exit !($1 < 0.6)}' /proc/loadavg && [ "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)" -ge 900 ]; do
  n=$((n+1)); [ $n -eq 1 ] && say "waiting for an idle board"; sleep 60
done
say "board idle: $(free -m | awk 'NR==2{print "avail_mb="$7}') load=$(cut -d' ' -f1 /proc/loadavg) disk_free=$(df -h ~ | awk 'NR==2{print $4}')"
cd $D && python3 campaign3hr.py > $D/HR.out 2>&1
rc=$?
say "campaign3hr exit $rc"
[ -e $D/ABORT ] && say "ABORT: $(cat $D/ABORT)"
nice -n 10 python3 $D/analyze3w.py --root $D --out $D/all_results3w_HR.json >> "$LOG" 2>&1
nice -n 10 python3 $D/analyze3w.py --start 60 --root $D --out $D/all_results3w_HR_from60.json >> "$LOG" 2>&1
tar czf $D/logs_HR.tgz -C $D $(cd $D && ls -d logs/HR_* 2>/dev/null) CAMPAIGN.log >> "$LOG" 2>&1
say "packed logs_HR.tgz"
exit 0
