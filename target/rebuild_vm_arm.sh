#!/bin/bash
# Host side (Linux/WSL): build hangwatchd + demos for aarch64le with qcc, create a
# QNX 8.0 aarch64le QEMU image with mkqnximage, boot it headless.
#   ./target/rebuild_vm_arm.sh [vm_dir]      default ~/qnxvm-arm, IP 192.168.122.51
# Needs qemu-system-aarch64 (apt install qemu-system-arm qemu-efi-aarch64).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VM_DIR="${1:-$HOME/qnxvm-arm}"
IP="${LENS_ARM_IP:-192.168.122.51}"
source "$HOME/qnx800/qnxsdp-env.sh" >/dev/null
OUT="$HERE/build-aarch64le"
CFLAGS=(-Vgcc_ntoaarch64le -std=gnu11 -Wall -Wextra -Werror -O2)
mkdir -p "$OUT" "$VM_DIR"
for prog in deadlock_demo hog_demo mutex_demo inversion_demo orphan_demo; do
    qcc "${CFLAGS[@]}" -o "$OUT/$prog" "$HERE/src/$prog.c" -lslog2 || exit 1
    qcc "${CFLAGS[@]}" -DHANGWATCH_FIXED -o "$OUT/${prog}_fixed" "$HERE/src/$prog.c" -lslog2 || exit 1
done
qcc "${CFLAGS[@]}" -o "$OUT/hangwatchd" "$HERE"/hangwatchd/*.c -lslog2 || exit 1
cd "$VM_DIR" || exit 1
if [ ! -d local ]; then
    mkqnximage --type=qemu --arch=aarch64le --ssh-ident="$HOME/.ssh/id_ed25519.pub" \
        --hostname=hangwatch-arm --cpu=2 --ram=1G </dev/null >"$HOME/qnxvm-arm-create.log" 2>&1 || {
        echo "mkqnximage create failed; see ~/qnxvm-arm-create.log"; exit 1; }
fi
mkdir -p local/lens local/snippets
cp "$OUT"/*_demo "$OUT"/*_fixed "$OUT/hangwatchd" "$HERE/lens_demo.sh" local/lens/
cp "$HERE/hangwatch_demo.build" local/snippets/system_files.custom
timeout 30 mkqnximage --stop </dev/null >/dev/null 2>&1
timeout 600 mkqnximage --ip="$IP" --build --run=-h </dev/null >"$HOME/qnxvm-arm-run.log" 2>&1
for _ in $(seq 1 36); do
    if ssh -n -o StrictHostKeyChecking=no -o ConnectTimeout=5 "root@$IP" true 2>/dev/null; then
        echo "QNX aarch64le target up at $IP"; exit 0
    fi
    sleep 5
done
echo "aarch64le target did not come up; see ~/qnxvm-arm-run.log and $VM_DIR/output/qemu.out"; exit 1
