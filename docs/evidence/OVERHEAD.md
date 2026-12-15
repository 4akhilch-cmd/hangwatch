# hangwatchd footprint on QNX 8.0

Measured with QNX's `hogs -i 3 -s 2` (three 2-second samples) while `hangwatchd` scanned a full running system at its default 1 s interval, with the buggy demos running. The figures are for our own daemon only; the raw rows are in the committed captures.

| Target | Threads scanned | CPU time per 2 s sample | Share of one CPU | Memory | Binary (`qcc -O2`, with symbols) | Capture |
|---|---|---|---|---|---|---|
| QNX 8.0 x86_64 (QEMU + KVM, 2 vCPUs) | ~127 | 4 / 6 / 8 ms | 0.2-0.4 % | 2868 KB | 28,600 bytes | [`samples/incident_bugs/hogs.txt`](../../samples/incident_bugs/hogs.txt) (PID 421890) |
| QNX 8.0 aarch64le (QEMU `virt`, emulated Cortex-A57, no KVM) | ~115 | 57 / 76 / 81 ms | 3-4 % | 2868 KB | 29,216 bytes | [`samples/incident_aarch64_bugs/hogs.txt`](../../samples/incident_aarch64_bugs/hogs.txt) (PID 602114) |

The aarch64le figure is inflated by full CPU emulation (QEMU TCG); on x86_64 with hardware virtualisation the daemon costs well under half a percent of one core.

What deploying it takes: one binary added to the image (`target/hangwatch_demo.build`, line 6) and started from a startup script (`target/lens_demo.sh` does `hangwatchd -t 2 &`), no kernel patches, and abilities it does not need are dropped at start-up with `procmgr_ability()` (`target/hangwatchd/hw_safety.c`).
