#!/bin/bash
# Host side (Linux/WSL): build demos, rebuild the mkqnximage QEMU image, boot it
# headless and write its IP to ~/vm-ip.
#   ./target/rebuild_vm.sh [vm_dir]
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VM_DIR="${1:-$HOME/qnxvm}"
source "$HOME/qnx800/qnxsdp-env.sh" >/dev/null
bash "$HERE/build.sh" "$VM_DIR" || exit 1
cd "$VM_DIR" || exit 1
timeout 30 mkqnximage --stop </dev/null >/dev/null 2>&1
IP="${LENS_TARGET_IP:-192.168.122.50}"   # static: DHCP on WSL's virbr0 was unreliable
timeout 240 mkqnximage --ip="$IP" --build --run=-h </dev/null >"$VM_DIR/run.log" 2>&1
for _ in $(seq 1 24); do
    if ssh -n -o StrictHostKeyChecking=no -o ConnectTimeout=5 "root@$IP" true 2>/dev/null; then
        echo "$IP" > "$HOME/vm-ip"
        echo "QNX target up at $IP"
        exit 0
    fi
    sleep 5
done
echo "QNX target did not come up; see $VM_DIR/run.log and $VM_DIR/output/qemu.out"
exit 1
