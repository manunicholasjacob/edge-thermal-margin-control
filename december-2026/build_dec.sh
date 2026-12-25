#!/bin/bash
# December pipeline: windowed analysis -> model check -> closed-form check -> macros -> robustness checks -> figures.
# Usage: build_dec.sh <root with logs/, calib.json, e1_profiles.json> <out dir>
# Run from the directory that holds the scripts (december-2026/ in the artifact).
set -e
ROOT="$1"; OUT="${2:-out}"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT"
python "$HERE/analyze3w.py" --root "$ROOT" --out "$OUT/all_results3w.json"
python "$HERE/analyze3w.py" --legacy --root "$ROOT" --out "$OUT/all_results3_legacy.json"
python "$HERE/analyze3w.py" --start 60 --root "$ROOT" --out "$OUT/all_results3w_from60.json"
python "$HERE/model_dec.py" "$ROOT" "$OUT/all_results3w.json" "$OUT/model_dec.json"
python "$HERE/model_dec.py" "$ROOT" "$OUT/all_results3_legacy.json" "$OUT/model_dec_legacy.json"
python "$HERE/pk_dec.py" "$ROOT" "$OUT/all_results3w.json" "$OUT/pk_dec.json"
F="python $HERE/fill_dec.py"
$F "$OUT/all_results3w.json" "$ROOT/calib.json" "$ROOT/e1_profiles.json" "$OUT/model_dec.json" "$OUT/numbers_dec.tex"
EXCLUDE_GATEFAIL=1 $F "$OUT/all_results3w.json" "$ROOT/calib.json" "$ROOT/e1_profiles.json" "$OUT/model_dec.json" "$OUT/numbers_dec_excl.tex"
$F "$OUT/all_results3_legacy.json" "$ROOT/calib.json" "$ROOT/e1_profiles.json" "$OUT/model_dec_legacy.json" "$OUT/numbers_dec_legacy.tex"
$F "$OUT/all_results3w_from60.json" "$ROOT/calib.json" "$ROOT/e1_profiles.json" "$OUT/model_dec.json" "$OUT/numbers_dec_from60.tex"
python "$HERE/gate_check.py" "$OUT/numbers_dec.tex" "$OUT/numbers_dec_excl.tex" ndGateExclChanges >> "$OUT/numbers_dec.tex"
python "$HERE/gate_check.py" "$OUT/numbers_dec.tex" "$OUT/numbers_dec_legacy.tex" ndLegacyFlips >> "$OUT/numbers_dec.tex"
python "$HERE/gate_check.py" "$OUT/numbers_dec.tex" "$OUT/numbers_dec_from60.tex" ndSixtyFlips >> "$OUT/numbers_dec.tex"
python "$HERE/make_figs_dec.py" "$OUT/all_results3w.json" "$OUT/model_dec.json" "$ROOT/calib.json" "$OUT/figures"
echo "pipeline done -> $OUT"
