#!/bin/bash
# Harness-fix rerun (PREREG.md note of 24 Dec 2026): the two E9 REPLAY runs of replication 1
# (profiles A and B) failed because campaign3.py looked for the replay source under the name
# "..._convex_r1" while E9 names it "..._convex_floor40_r1". Symlinks now give the expected name.
# This reruns only those two runs (campaign3.py is resumable and skips every run with _DONE),
# in the gap after E9 and before Block F: e9_chain_F.sh waits at its idle check while a
# campaign3.py process exists, so a placeholder process holds it there until the rerun starts.
T3=/home/manu/thermal3
LOG=$T3/e9_chain_rerun.log
say() { echo "[$(date -u +%FT%TZ)] $*" >> "$LOG"; }
say "armed pid $$"
until grep -q "analyze3.py on E1-E9" $T3/e9_chain_F.log 2>/dev/null; do sleep 5; done
bash -c 'exec -a campaign3.py-hold sleep 7200' &
HOLD=$!
say "placeholder $HOLD holds e9_chain_F.sh at its idle check"
until grep -q "packed logs_E1E9" $T3/e9_chain_F.log 2>/dev/null; do sleep 5; done
sleep 30
cd $T3
python3 campaign3.py --blocks E9 > $T3/e9_rerun.out 2>&1 &
RUN=$!
sleep 5
kill $HOLD 2>/dev/null
say "rerun started (pid $RUN), placeholder released"
wait $RUN
say "rerun exit $?: $(grep -c FAIL $T3/e9_rerun.out) FAIL lines"
