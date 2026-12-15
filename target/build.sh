#!/bin/bash
# Builds hangwatchd and the demo programs with qcc (QNX SDP 8.0, x86_64) and
# adds them to a mkqnximage QEMU image.
#   ./target/build.sh [vm_dir]        default vm_dir: ~/qnxvm
# Each demo is built twice: the buggy version and <name>_fixed (-DHANGWATCH_FIXED).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VM_DIR="${1:-$HOME/qnxvm}"
[ -n "${QNX_HOST:-}" ] || source "$HOME/qnx800/qnxsdp-env.sh" >/dev/null

OUT="$HERE/build"
CFLAGS=(-Vgcc_ntox86_64 -std=gnu11 -Wall -Wextra -Werror -O2)
mkdir -p "$OUT"
for prog in deadlock_demo hog_demo mutex_demo inversion_demo orphan_demo; do
    qcc "${CFLAGS[@]}" -o "$OUT/$prog" "$HERE/src/$prog.c" -lslog2
    qcc "${CFLAGS[@]}" -DHANGWATCH_FIXED -o "$OUT/${prog}_fixed" "$HERE/src/$prog.c" -lslog2
done
qcc "${CFLAGS[@]}" -o "$OUT/hangwatchd" "$HERE"/hangwatchd/*.c -lslog2
echo "built: $(cd "$OUT" && ls | tr '\n' ' ')"

if [ -d "$VM_DIR/local" ]; then
    mkdir -p "$VM_DIR/local/lens"
    cp "$OUT"/*_demo "$OUT"/*_fixed "$OUT/hangwatchd" "$HERE/lens_demo.sh" "$VM_DIR/local/lens/"
    cp "$HERE/hangwatch_demo.build" "$VM_DIR/local/snippets/system_files.custom"
    echo "installed into $VM_DIR (rebuild with: ./target/rebuild_vm.sh)"
fi