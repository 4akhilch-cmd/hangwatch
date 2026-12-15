# QNX 8.0 aarch64le evidence (QEMU virt, Cortex-A57)

The same `hangwatchd` and demo sources, cross-built with `qcc -Vgcc_ntoaarch64le -Werror`, run on a QNX 8.0.0 **aarch64le** target (`mkqnximage --type=qemu --arch=aarch64le`, QEMU `virt`, 2x Cortex-A57). Reproduce with `./target/rebuild_vm_arm.sh` then `./target/run_demo.sh bugs incident_aarch64_bugs 192.168.122.51`. This is emulated ARM, not physical Raspberry Pi hardware; it shows the ARM build, the `sync_t` owner read and ELF lock naming work on aarch64le.

## Target
```
$ uname -a
QNX hangwatch-arm 8.0.0 2026/10/30-09:09:47EDT QEMU_virt aarch64le
$ pidin info
CPU:AARCH64 Release:8.0.0  FreeMem:863MB/1024MB BootTime:Dec 15 15:42:57 UTC 2026
Processes: 19, Threads: 105
Processor1: 1092604016 Cortex-A57 0MHz FPU 
Processor2: 1092604016 Cortex-A57 0MHz FPU 
```
## Binaries
```
$ file target/build-aarch64le/hangwatchd target/build-aarch64le/mutex_demo
hangwatchd: ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /usr/lib/ldqnx-64.so.2, with debug_info, not stripped
mutex_demo: ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /usr/lib/ldqnx-64.so.2, with debug_info, not stripped
```
## hangwatchd on the target (`slog2info -b hangwatchd`)
```
hangwatchd started on QNX 8.0.0: interval 1000 ms, confirm 3 scans, unused abilities locked
HANG mutex cycle confirmed after 3 scans: 618516/2 -> 618516/3
kernel trace of the hang (2 s) for System Profiler: /tmp/hangwatch-mutex-41058.kev
HANG ipc cycle confirmed after 3 scans: 614414/1 -> 614415/1
```
## Host analysis of the capture (`samples/incident_aarch64_bugs`)
```
$ hangwatch analyze samples/incident_aarch64_bugs --offline
RELEASE GATE: BLOCKED (2 critical)
Explanation: config_writer waits for stats_lock (mutex_demo+0x2010), held by stats_reporter; stats_reporter waits for cfg_lock
config_writer waits for stats_lock (mutex_demo+0x2010), held by stats_reporter
stats_reporter waits for cfg_lock (mutex_demo+0x2008), held by config_writer
```
The lock names come from the aarch64 ELF symbols: `stats_lock` is at `mutex_demo+0x2010` in this build (`+0x2008` in the x86_64 build), so the name is resolved per binary, not hard-coded. Starvation is reported as MEDIUM here because the second CPU stays idle (the victim is pinned with `ThreadCtl(_NTO_TCTL_RUNMASK)`), while `slog2` shows the real deadline misses.

## Fix verified on aarch64le
```
$ hangwatch verify samples/incident_aarch64_bugs samples/incident_aarch64_fixed
PASS: all critical/high issues fixed and no new high+ regressions.
FIXED         │ CRITICAL  │ deadlock       │ deadlock_demo  │ IPC deadlock cycle: deadlock_demo(614414) <-> deadlock_demo(614415)
FIXED         │ CRITICAL  │ mutex_deadlock │ mutex_demo     │ Mutex deadlock: mutex_demo:config_writer(618516:2) <->
FIXED         │ MEDIUM    │ cpu_hog        │ hog_demo       │ CPU hog: hog_demo (pid 618517) using 0.98 CPUs (49% total)
FIXED         │ MEDIUM    │ starvation     │ hog_demo       │ Thread starvation: sensor_loop (prio 10r) starved by telemetry_compress (prio 60f)
STILL PRESENT │ MEDIUM    │ log_anomaly    │ hog_demo       │ Repeated error/deadline log (48x in lens_hog): sensor_loop deadline miss: <N> misses
FIXED         │ LOW       │ log_anomaly    │ mutex_demo     │ Repeated log burst (26x in lens_mutex): no progress for <N> s: worker threads stuck
```
