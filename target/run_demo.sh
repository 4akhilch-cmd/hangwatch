#!/bin/bash
# Host side (Linux/WSL): run the Hangwatch demo on the QEMU target and capture
# diagnostics into samples/<name>/.
#   ./target/run_demo.sh [bugs|fixed|healthy] [sample_name] [target_ip]
#   bugs     start the buggy demos + hangwatchd, wait, capture
#   fixed    start the corrected demos (*_fixed) + hangwatchd, wait, capture
#   inversion | inversion_fixed   priority-inversion scenario (bug / fix)
#   healthy  stop every demo, capture a clean baseline
# Captures N=3 snapshots 2 s apart (pidin_K.txt, hangwatch_K.json), then
# hogs, slog2info (demo buffers only), pidin info and the image buildfiles.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
MODE="${1:-bugs}"
NAME="${2:-incident_$MODE}"
IP="${3:-$(cat "$HOME/vm-ip")}"
OUT="$HERE/../samples/$NAME"
LENS_DEMO="${LENS_DEMO:-/system/bin/lens_demo.sh}"
SSH=(ssh -n -o StrictHostKeyChecking=no -o ConnectTimeout=5 "root@$IP")
rm -rf "$OUT"; mkdir -p "$OUT"

if [ "$MODE" = "healthy" ]; then
    "${SSH[@]}" "$LENS_DEMO stop"
    sleep 3
else
    "${SSH[@]}" "$LENS_DEMO $MODE 3 >/dev/null 2>&1 </dev/null &"
    if [ "$MODE" = "hostage" ]; then
        sleep 4   # freeze peer b while a waits on it: SIGSTOP, as a debugger would
        "${SSH[@]}" 'kill -STOP $(pidin -p deadlock_demo -F "%a" | tr -d " " | grep -E "^[0-9]+$" | sort -u | sed -n 2p)'
    fi
    sleep 15
fi
for k in 1 2 3; do
    "${SSH[@]}" 'pidin -F "%a %b %28n %h %p %J %B"' > "$OUT/pidin_$k.txt"
    "${SSH[@]}" 'cat /dev/hangwatch 2>/dev/null' > "$OUT/hangwatch_$k.json"
    [ -s "$OUT/hangwatch_$k.json" ] || rm -f "$OUT/hangwatch_$k.json"
    [ $k -lt 3 ] && sleep 2
done
"${SSH[@]}" 'hogs -i 3 -s 2'  > "$OUT/hogs.txt"
"${SSH[@]}" 'slog2info'       > "$OUT/slog2info.txt"
"${SSH[@]}" 'pidin info'      > "$OUT/pidin_info.txt"
KEV=$("${SSH[@]}" 'ls -t /tmp/hangwatch-*.kev 2>/dev/null | head -n 1' || true)
if [ -n "$KEV" ]; then
    scp -q -o StrictHostKeyChecking=no -o ConnectTimeout=5 "root@$IP:$KEV" "$OUT/kernel.kev" 2>/dev/null || true
fi
cp "$HOME/qnxvm/output/build/system.build" "$HOME/qnxvm/output/build/ifs.build" "$OUT/" 2>/dev/null || true
wc -l "$OUT"/*