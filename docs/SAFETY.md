# Safety, Privilege Model, and Known Limits

> **Development and test targets only.** `/dev/hangwatch` is unauthenticated and read-only (`0444`), and `hangwatchd` inspects all processes via procfs. Do not deploy on production targets as is without wrapping it in a QNX `secpol` policy and restricting access.

## What `hangwatchd` Reads and Why

- **Why `/proc/<pid>/as` and `/proc/<pid>/pmap`:** `devctl(DCMD_PROC_TIDSTATUS)` returns the blocked thread's state (`STATE_MUTEX`) and the virtual address of the mutex (`blocked.sync.sync`), but not which thread owns it or what symbol it corresponds to. `read_mutex_owner()` (`target/hangwatchd/hw_scan.c:63`) opens `/proc/<pid>/as` with `O_RDONLY` and reads `sizeof(sync_t)` bytes at that address; `locate_sync()` (`hw_scan.c:89`) reads `/proc/<pid>/pmap` to compute the base-relative offset so the host can resolve ELF symbol names.
- **Strictly read-only:** `hangwatchd` never writes to another process's memory, never changes thread priorities, and never sends signals on its own. Optional kernel tracing (`-t <seconds>`) spawns `tracelogger` only when a hang is confirmed.
- **Mid-scan process exit handling:**
  - In `scan_process()` (`hw_scan.c:169`), if `open("/proc/<pid>/ctl", O_RDONLY) < 0` the process is skipped immediately; the thread loop stops cleanly when `devctl(fd, DCMD_PROC_TIDSTATUS, ...)` stops returning `EOK`, and `close(fd)` always runs.
  - In `read_mutex_owner()` (`hw_scan.c:63`), if `open("/proc/<pid>/as", O_RDONLY) < 0` or `pread()` returns fewer than `sizeof(sync_t)` bytes, it closes `fd` and returns `0` so the scan continues uninterrupted.

## Empirical Owner Encoding & Version Guard

- **Not a public API:** Extracting the mutex owner thread ID via `sync.__owner & 0xffffu` (`OWNER_TID_MASK`) was verified empirically on QNX Neutrino 8.0.0.
- **QNX 8.0 version guard (`hw_version_guard()` in `target/hangwatchd/hw_safety.c:23`):** At startup, `hangwatchd` calls `uname(&u)` and checks `strncmp(u.release, "8.0", 3) == 0`. On any other release, `hw_owner_layout_ok` is set to `0` and `read_mutex_owner()` returns `0` (falling back to procfs thread states only).

## Privilege Model & Ability Drop

- **Root requirement:** Opening `/proc/<pid>/ctl` and `/proc/<pid>/as` across processes requires `root` (or matching procfs abilities).
- **Least-privilege drop (`hw_drop_abilities()` in `target/hangwatchd/hw_safety.c:38`):** Once `/dev/hangwatch` is attached, `hangwatchd` calls `procmgr_ability(0, ...)` with `PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK` for `REBOOT`, `SETUID`, `SETGID`, `SPAWN_SETUID`, `SPAWN_SETGID`, `CLOCKSET`, `CHROOT`, `INTERRUPT`, `PATHSPACE`, `RLIMIT`, and `CONFSET`.
- **Optional recovery hook (`-x CMD` in `target/hangwatchd/hangwatchd.c:91`):** Off by default. When explicitly enabled with `-x`, `start_recovery()` runs `sh -c CMD hangwatch <kind> <pids...>` once per confirmed hang and `check_recovered()` logs `HANG <kind> cleared <N> ms after recovery action` once the cycle disappears.

## Limits (Known Blind Spots)

- **Semaphore and condvar waits:** Semaphores and condition variables have no single kernel-recorded owner; blocked threads are shown in thread tables and blame chains, never reported as cycles.
- **Thread-ID reuse on orphaned mutexes:** If a thread exits holding a normal mutex and a newly spawned thread reuses its tid before the next scan, the mutex appears owned by the new thread. `hangwatchd` mitigates this by checking `owner_alive` within the same scan (`hw_json.c`).
- **Fallback `pidin`-only mode:** Without `hangwatchd`, `pidin` reads threads one at a time, so a brief lock handoff can look like a cycle in a single snapshot. Multi-snapshot persistence downgrades single-frame findings, and daemon-confirmed owners always take precedence when `/dev/hangwatch` is present.
- **Scope:** Out of scope are resource-manager-internal stalls (where no `SEND`/`REPLY`/`MUTEX` wait edge is exposed) and kernel hangs.
