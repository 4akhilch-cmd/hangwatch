#!/usr/bin/env bash
# Live detection matrix on the QNX 8.0 QEMU target (run from WSL).
# Each run restarts one scenario, captures it with target/run_demo.sh, analyzes it,
# then scripts/matrix_report.py writes docs/evidence/MATRIX.md and matrix.csv.
#   bash scripts/matrix.sh                   capture every scenario, then report
#   SKIP_CAPTURE=1 bash scripts/matrix.sh    re-analyze existing runs, then report
#   ONLY="orphan orphan_fixed" bash scripts/matrix.sh   capture only these scenarios
# Holds ~/target.lock per capture (target/locked.sh) so others can share the target.
# Only our own demo programs are measured (QNX non-commercial licence).
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
HW="$HOME/hwvenv/bin/hangwatch"
declare -A RUNS=([bugs]=10 [fixed]=10 [healthy]=5 [inversion]=5 [inversion_fixed]=5 [orphan]=5 [orphan_fixed]=5 [hostage]=5 [hostage_fixed]=5)
ORDER="bugs fixed healthy inversion inversion_fixed orphan orphan_fixed hostage hostage_fixed"

echo "[matrix] installing the current hangwatch into ~/hwvenv"
rm -rf ~/hwsrc && mkdir -p ~/hwsrc
cp -r "$REPO/hangwatch" "$REPO/pyproject.toml" "$REPO/README.md" "$REPO/LICENSE" ~/hwsrc/
~/hwvenv/bin/pip -q install --force-reinstall --no-deps ~/hwsrc

for mode in $ORDER; do
    for k in $(seq 1 "${RUNS[$mode]}"); do
        dir="$REPO/samples/matrix/${mode}_${k}"
        if [ -z "${SKIP_CAPTURE:-}" ] && { [ -z "${ONLY:-}" ] || [[ " $ONLY " == *" $mode "* ]]; }; then
            echo "[matrix] capture $mode $k/${RUNS[$mode]}"
            bash "$REPO/target/locked.sh" bash "$REPO/target/run_demo.sh" "$mode" "matrix/${mode}_${k}" >/dev/null 2>&1
        fi
        [ -d "$dir" ] && "$HW" analyze "$dir" --offline --json "$dir/findings.json" >/dev/null 2>&1
    done
done
~/hwvenv/bin/python "$REPO/scripts/matrix_report.py" "$REPO/samples/matrix" "$REPO/docs/evidence"
