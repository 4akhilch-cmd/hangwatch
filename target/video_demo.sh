#!/bin/bash
# Guided demo for the video: types each command, runs it for real against the
# QEMU target, and waits for Enter before the next step.
#   bash target/video_demo.sh            (run from the repo root, in WSL)
# Needs: target booted (./target/rebuild_vm.sh) and hangwatch installed in ~/hwvenv
# (python3 -m venv ~/hwvenv && ~/hwvenv/bin/pip install <copy of this repo>).
set -u
cd "$(dirname "$0")/.." || exit 1
IP="${LENS_TARGET_IP:-192.168.122.50}"
HW="${HANGWATCH:-$HOME/hwvenv/bin/hangwatch}"
SSH="ssh -o StrictHostKeyChecking=no root@$IP"
export COLUMNS="${COLUMNS:-120}"

say() {   # type a command slowly, then run it
    printf '\n\033[1;32m$\033[0m '
    local i
    for ((i = 0; i < ${#1}; i++)); do printf '%s' "${1:i:1}"; sleep 0.03; done
    printf '\n'
    eval "$1"
}
pause() { read -r -p $'\n\033[2m[Enter]\033[0m ' _; clear; }

$SSH -n '/system/bin/lens_demo.sh stop' >/dev/null 2>&1
rm -rf incidents
clear
say "$SSH -n uname -a"; pause
say "$SSH -n '/system/bin/lens_demo.sh bugs 2 >/dev/null 2>&1 </dev/null &'"
say "timeout 25 $HW watch --host $IP --interval 1 --out incidents"; pause
say "$SSH -n 'cat /dev/hangwatch' | grep -E '\"state\": \"(SEND|MUTEX)\"|kind'"
say "$SSH -n 'slog2info -b hangwatchd'"; pause
say "ls incidents/*/ && head -3 incidents/*/MANIFEST.sha256"; pause
say "./target/run_demo.sh bugs video_bugs >/dev/null && ./target/run_demo.sh fixed video_fixed >/dev/null"
say "$HW verify samples/video_bugs samples/video_fixed --html reports/video_verify.html"; pause
say "$HW check samples/video_fixed --fail-on high && echo CI GATE: PASS"; pause
say "./target/run_demo.sh orphan video_orphan >/dev/null && grep orphan samples/video_orphan/pidin_3.txt"
say "$HW analyze samples/video_orphan --binary ~/qnxvm/local/lens/orphan_demo --offline | grep -m1 -A4 'Orphaned mutex'"; pause
say "sed -n 10,16p docs/evidence/MATRIX.md | cut -d'|' -f2,3,5,6 | column -t -s'|'"
