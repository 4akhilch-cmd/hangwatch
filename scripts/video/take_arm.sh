#!/bin/bash
# Short real terminal take on the QNX 8.0 aarch64le QEMU target (192.168.122.51).
#   script -q -T video/take_arm.timing video/take_arm.typescript -c "bash scripts/video/take_arm.sh"
set -u
cd "$(dirname "$0")/../.." || exit 1
export PATH="$HOME/hwvenv/bin:$PATH" COLUMNS=96 LINES=28
ARM="ssh arm"
say() {
    printf '\n\033[1;32m$\033[0m '
    local i
    for ((i = 0; i < ${#1}; i++)); do printf '%s' "${1:i:1}"; sleep 0.02; done
    printf '\n'
    eval "$1"
}
$ARM '/system/bin/lens_demo.sh stop' >/dev/null 2>&1
clear
say "ssh arm -n uname -a"
$ARM '/system/bin/lens_demo.sh bugs </dev/null >/dev/null 2>&1 &'
sleep 9
say "ssh arm -n 'slog2info -b hangwatchd' | grep -E 'HANG' | tail -2 | sed 's/.*main *0 *//'"
sleep 1.5
say "hangwatch analyze samples/incident_aarch64_bugs --offline | grep -m2 'waits for'"
sleep 3
$ARM '/system/bin/lens_demo.sh stop' >/dev/null 2>&1
