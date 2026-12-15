# Verify Hangwatch in 5 minutes

Five fast, self-contained checks — no QNX target required. Every file below is a real capture or build transcript from QNX 8.0.0 (QEMU x86_64, built with `qcc` from SDP 8.0 and `mkqnximage`). The same daemon also runs on a QNX 8.0 **aarch64le** target (QEMU `virt`, Cortex-A57): both cycles confirmed, locks named from the ARM ELF, fix verified ([`docs/evidence/AARCH64.md`](evidence/AARCH64.md)).

---

## 1. Live replay: red cycles with ELF-resolved lock names (45 s)

- **Open:** [4akhilch-cmd.github.io/hangwatch/live.html](https://4akhilch-cmd.github.io/hangwatch/live.html) (or run `hangwatch dashboard --replay samples/live_session`)
- **What you should see:**
  - Healthy baseline (`Release gate: Pass`) transitions into red hang cycles around `T+00:13`:
    - **IPC deadlock:** `deadlock_demo:ipc_main` ↔ `deadlock_demo:ipc_main` (`MsgSend` cycle).
    - **Mutex deadlock:** `config_writer` ↔ `stats_reporter` with ELF-resolved C lock names **`stats_lock`** (owner `tid 3`) and **`cfg_lock`** (owner `tid 2`).
    - **Starvation:** `telemetry_compress` (FIFO prio 60) preempting `sensor_loop` (RR prio 10).
  - Around `T+00:42`, the fixed builds start on the target and the gate flips back to **`Pass`**.

---

## 2. Real QNX SDP 8.0 `qcc` build & on-target transcript (60 s)

- **Open:** [`docs/evidence/BUILD.md`](evidence/BUILD.md)
- **What you should see:**
  - `qcc -Vgcc_ntox86_64 -std=gnu11 -Wall -Wextra -Werror` and `qcc -Vgcc_ntoaarch64le -std=gnu11 -Wall -Wextra -Werror` compiling `target/hangwatchd/*.c` with **0 warnings**, plus 10 bug/fixed demo binaries.
  - `file` and `ntox86_64-readelf -d` confirming real QNX 8.0 ELF PIE binaries linked against `libslog2.so.1` and `libc.so.6`.
  - Live target `slog2info -b hangwatchd` output confirming both cycles after 3 scans, writing a 351 KB `.kev` kernel trace (`/tmp/hangwatch-mutex-19869.kev`), and `-x` recovery clearing a mutex cycle in 1021 ms.

---

## 3. Raw `pidin` vs. Hangwatch finding ("Check it yourself" line numbers) (60 s)

- **Run (or open):**
  ```bash
  hangwatch analyze samples/incident_bugs \
    --binary samples/incident_bugs/bin/mutex_demo \
    --binary samples/incident_bugs/bin/deadlock_demo \
    --binary samples/incident_bugs/bin/hog_demo --offline
  ```
  Or open the rendered report: [4akhilch-cmd.github.io/hangwatch/report.html](https://4akhilch-cmd.github.io/hangwatch/report.html)
- **Compare against raw [`samples/incident_bugs/pidin_1.txt`](../samples/incident_bugs/pidin_1.txt):**
  - Lines **115–116:** `deadlock_demo` (PIDs `729103` and `729104`) `SEND`-blocked on each other.
  - Lines **118–119:** `mutex_demo` (PID `729109`) `config_writer` (`MUTEX (0x362c41c008) 729109-03`) and `stats_reporter` (`MUTEX (0x362c41c010) 729109-02`) — raw hex addresses in `pidin`, resolved by Hangwatch to **`stats_lock`** and **`cfg_lock`** via `/proc/<pid>/pmap` + ELF symbols.
  - Lines **121–122:** `hog_demo` `sensor_loop` (`10r READY`) starved by `telemetry_compress` (`60f RUNNING`).
- **Verify the fix:** Run `hangwatch verify samples/incident_bugs samples/incident_fixed` → `PASS: all critical/high issues fixed and no new high+ regressions.`

---

## 4. Beyond our own demos: QNX's `devc-ser8250` serial driver hostage (45 s)

- **Open:** [4akhilch-cmd.github.io/hangwatch/system_hostage.html](https://4akhilch-cmd.github.io/hangwatch/system_hostage.html) (capture: [`samples/incident_system_hostage`](../samples/incident_system_hostage))
- **What you should see:**
  - Zero demo binaries involved: stopping QNX's own `devc-ser8250` serial driver (PID `49157`) with `SIGSTOP` flags `ksh` (PID `57351`) and `sh` (`echo > /dev/ser1`, PID `13594645`) as `HIGH` `hostage` clients `REPLY`-blocked on a stopped server (`pidin.txt:23–26, 115`).
  - Interrupt threads (`254i INTR`) remain active while the receive thread is `STOPPED` — caught because the hostage rule checks whether any thread can receive or run.

---

## 5. Full 55/55 live matrix & one-command offline gate (60 s)

- **Open:** [`docs/evidence/MATRIX.md`](evidence/MATRIX.md) (per-run CSV: [`docs/evidence/matrix.csv`](evidence/matrix.csv))
- **What you should see:**
  - **55/55 runs pass** across 9 scenarios (`bugs`, `fixed`, `healthy`, `inversion`, `inversion_fixed`, `orphan`, `orphan_fixed`, `hostage`, `hostage_fixed`) on a full running QNX 8.0 system (118–132 threads per scan).
  - **0 unexpected critical/high findings** (0 false alarms on system daemons).
  - Median detection on our demo programs: **2.5 s** (IPC `2.2 / 2.5 / 3.0 s`, mutex `2.1 / 2.5 / 3.0 s`, 1 s scans × 3 confirmations).
- **Optional one-command local verification:** `python scripts/judge.py` runs `ruff`, `mypy --strict`, `pytest` (96 tests, ~95% coverage), link/claim checks, and all 4 before/after `verify` pairs offline.
