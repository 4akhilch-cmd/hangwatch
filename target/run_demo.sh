#!/bin/bash
# Host side (Linux/WSL): capture QNX diagnostics from the QEMU target into
# samples/<name>/ for QNX Lens.
#   ./target/run_demo.sh [bugs|healthy] [sample_name] [target_ip]
#   bugs    (default) start both demo bugs, wait 15 s, then capture
#   healthy stop the demo bugs, then capture a clean baseline
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
MODE="${1:-bugs}"
NAME="${2:-demo_live}"
IP="${3:-$(cat "$HOME/vm-ip")}"
OUT="$HERE/../samples/$NAME"
SSH=(ssh -n -o StrictHostKeyChecking=no -o ConnectTimeout=5 "root@$IP")
mkdir -p "$OUT"

"${SSH[@]}" 'slay -f deadlock_demo hog_demo >/dev/null 2>&1; rm -f /tmp/lens_*.chan'
if [ "$MODE" = "bugs" ]; then
    "${SSH[@]}" '/system/bin/lens_bugs.sh 3 >/dev/null 2>&1 </dev/null &'
    sleep 15
else
    sleep 3
fi
# Thread table with process + thread names (pidin "threads" layout plus prio).
"${SSH[@]}" 'pidin -F "%a %b %28n %h %p %J %B"' > "$OUT/pidin.txt"
"${SSH[@]}" 'hogs -i 3 -s 2'  > "$OUT/hogs.txt"
"${SSH[@]}" 'slog2info'       > "$OUT/slog2info.txt"
"${SSH[@]}" 'pidin info'      > "$OUT/pidin_info.txt"
cp "$HOME/qnxvm/output/build/system.build" "$HOME/qnxvm/output/build/ifs.build" "$OUT/" 2>/dev/null || true
wc -l "$OUT"/*
