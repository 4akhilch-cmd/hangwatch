#!/bin/bash
# Unattended terminal take for the demo video: every command runs for real
# against the QNX 8.0 QEMU target. Record it with:
#   script -q -T video/take.timing video/take.typescript -c "bash scripts/video/take.sh"
set -u
cd "$(dirname "$0")/../.." || exit 1
IP="${LENS_TARGET_IP:-192.168.122.50}"
export PATH="$HOME/hwvenv/bin:$PATH"   # so the commands read as `hangwatch ...`
# `ssh qnx` = root@$IP (Host qnx in ~/.ssh/config, StrictHostKeyChecking no, LogLevel ERROR)
SSH="ssh qnx"
HW=hangwatch
export COLUMNS=96 LINES=28

say() {   # type a command, then run it
    printf '\n\033[1;32m$\033[0m '
    local i
    for ((i = 0; i < ${#1}; i++)); do printf '%s' "${1:i:1}"; sleep 0.025; done
    printf '\n'
    eval "$1"
}
beat() { sleep "${1:-2}"; clear; }

$SSH -n '/system/bin/lens_demo.sh stop' >/dev/null 2>&1
rm -rf incidents
clear
say "$SSH -n uname -a"; sleep 1.5
say "$SSH -n '/system/bin/lens_demo.sh bugs </dev/null >/dev/null 2>&1'"
say "timeout 14 $HW watch --host $IP --interval 1 --out incidents"; beat 2
say "$SSH -n 'slog2info -b hangwatchd' | grep -E 'HANG|trace' | tail -3 | sed 's/.*main *0 *//'"; beat 3
say "$HW verify samples/incident_bugs samples/incident_fixed | head -22"; beat 3
say "$HW lint target/src --capture samples/incident_bugs --fixed samples/incident_fixed | grep PREDICTED"; beat 3
say "$HW analyze samples/incident_system_hostage --offline | grep -A2 'Hostage client: ksh'"; sleep 3
$SSH -n '/system/bin/lens_demo.sh stop' >/dev/null 2>&1
