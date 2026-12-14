#!/bin/bash
# Builds the demo programs with qcc (QNX SDP 8.0, x86_64) and adds them to a
# mkqnximage QEMU image.
#   ./target/build.sh [vm_dir]        default vm_dir: ~/qnxvm
# Needs: source ~/qnx800/qnxsdp-env.sh (done below if QNX_HOST is unset).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VM_DIR="${1:-$HOME/qnxvm}"
[ -n "${QNX_HOST:-}" ] || source "$HOME/qnx800/qnxsdp-env.sh" >/dev/null

OUT="$HERE/build"
mkdir -p "$OUT"
for prog in deadlock_demo hog_demo; do
    qcc -Vgcc_ntox86_64 -std=gnu11 -Wall -Wextra -O2 -o "$OUT/$prog" "$HERE/src/$prog.c" -lslog2
    echo "built $OUT/$prog"
done

mkdir -p "$VM_DIR/local/lens"
cp "$OUT/deadlock_demo" "$OUT/hog_demo" "$HERE/lens_bugs.sh" "$VM_DIR/local/lens/"
cp "$HERE/qnxlens_demo.build" "$VM_DIR/local/snippets/system_files.custom"
echo "installed into $VM_DIR (rebuild with: cd $VM_DIR && mkqnximage --build --run=-h)"
