# Devpost Submission Form — Hangwatch (Copy-Paste Ready)

Use the sections below directly in the Devpost submission form. Every number matches
[`README.md`](../README.md) and [`docs/evidence/MATRIX.md`](evidence/MATRIX.md).

---

## Project Name

`Hangwatch`

## Elevator Pitch (126 / 200 characters)

`On-target QNX 8.0 hang detector that catches deadlocks and starvation live, resolves C mutex names from ELF, and verifies the fix.`

## Thumbnail

Upload: [`docs/img/thumbnail.png`](img/thumbnail.png) (`1200x800`, 3:2, dark background `#0B0D12`, readable at 300 px)

## Category / Track

`QNX / Embedded Systems & Developer Tools`

## Built With (Tags)

`qnx-8.0`, `c`, `python`, `procfs`, `slog2`, `pyelftools`, `pyodide`, `webassembly`, `svg`, `mcp`, `sarif`, `typer`

## Try It Out Links

- **Pages Datasheet & Live Demo Hub:** `https://4akhilch-cmd.github.io/hangwatch/`
- **Live 60 s QNX 8.0 Dashboard Replay:** `https://4akhilch-cmd.github.io/hangwatch/live.html`
- **In-Browser Analyzer (Pyodide/WASM, zero upload):** `https://4akhilch-cmd.github.io/hangwatch/app.html`
- **QNX System Driver Hostage Report (`devc-ser8250`):** `https://4akhilch-cmd.github.io/hangwatch/system_hostage.html`
- **Before/After Fix Verification Report:** `https://4akhilch-cmd.github.io/hangwatch/verify.html`
- **Release v1.0.0 (`hangwatchd` x86_64 + aarch64le binaries):** `https://github.com/4akhilch-cmd/hangwatch/releases/tag/v1.0.0`
- **GitHub Repository:** `https://github.com/4akhilch-cmd/hangwatch`
- **QNX Codelabs PR:** `https://github.com/qnx/codelabs/pull/163`

## Video Demo URL

https://youtu.be/aEP7uGdcvpE (script: [`docs/VIDEO_SCRIPT.md`](VIDEO_SCRIPT.md))

---

## About the Project (<= 900 words)

### Inspiration — Why it matters on QNX
- **The failure mode in QNX markets is a stall, not a crash.** In a vehicle ECU, infusion pump, or robot controller, a deadlocked service stays alive and stops answering until a watchdog resets the board and wipes the evidence. Hangwatch confirms the cycle on target within seconds and freezes a SHA-256 bundle (and, with `-t`, a kernel trace) before anything resets.
- **On a microkernel a hang usually spans processes.** Drivers, file systems, and networking run as separate processes reached with `MsgSend()`, so hangs often cross process boundaries where no single-process debugger looks. `pidin` prints a hex address and an owner read one thread at a time (`729109 2 system/bin/mutex_demo config_writer 10r MUTEX (0x362c41c008) 729109-03 #0`); Hangwatch names the lock (`stats_lock`), re-reads the owner every scan, and proves the cycle.
- **Real-time behaviour makes hangs deterministic, so they can be gated.** Fixed priorities, priority inheritance, and synchronous message passing mean the same bug hangs the same way every run (55/55 in our matrix), making CI release gates practical.
- **Who uses it:** QNX application and middleware teams in automotive, medical, industrial, and robotics debugging field stalls, and CI owners gating hang regressions. Safety processes (ISO 26262, IEC 62304) expect before/after verification evidence; Hangwatch produces that evidence (it is not a certified tool).

### What it does
Hangwatch closes **Predict (`hangwatch lint`) -> Catch (`hangwatchd`) -> Verify (`hangwatch verify`)** across six real-time hang classes (plus QNX's own stopped `devc-ser8250` serial driver in `samples/incident_system_hostage`):

| Hang class | Where it bites in QNX markets | What Hangwatch gives the engineer |
|---|---|---|
| IPC deadlock (`MsgSend` cycle) | Two services calling each other (e.g. sensor-fusion and diagnostics) | Both processes, both `MsgSend` edges, frozen bundle |
| Mutex deadlock (ABBA) | Two threads taking two locks in opposite order | Lock names (`stats_lock`, `cfg_lock`), owners, `lint` source lines |
| Priority inversion | Classic real-time failure (1997 Mars Pathfinder); on QNX when `_NTO_CHF_FIXED_PRIORITY` disables inheritance | High-prio client, low-prio server, preempting mid-prio thread |
| Starvation | FIFO job (compression/logging) on a 10 ms control loop's CPU | Starved loop, hog, CPU share from `hogs` |
| Orphaned mutex | Error path exits holding a lock; waiter hangs with no cycle | Waiter, lock name (`calib_lock`), "owner tid N exited" |
| Hostage server | Driver/service stopped by debugger, crash handler, or `kill -STOP` | Blocked clients and stopped server, including QNX's own `devc-ser8250` |

### How we built it & Where QNX is used
- **Toolchain & target build ([`docs/evidence/BUILD.md`](evidence/BUILD.md)):** Built with QNX SDP 8.0 `qcc -Wall -Wextra -Werror` for both `x86_64` and `aarch64le` (0 warnings; 10 bug/fixed demo binaries), booted on QNX 8.0.0 QEMU x86_64 (`mkqnximage`) with live `slog2`, `.kev` kernel trace, `-x` recovery clearing a mutex cycle in 1021 ms, `hangwatch doctor`, and `hangwatch dashboard` SSE output.
- **Where QNX is used:** `target/hangwatchd/hangwatchd.c` (`resmgr_attach("/dev/hangwatch")`, `dispatch_*`, `start_trace` -> `tracelogger`, `start_recovery`, `slog2f`), `hw_scan.c` (`devctl(DCMD_PROC_TIDSTATUS)`, `read_mutex_owner` -> `/proc/<pid>/as` `sync_t.__owner`, `locate_sync` -> `/proc/<pid>/pmap`), `hw_safety.c` (`procmgr_ability`, `uname` guard), `hw_graph.c`, `target/hangwatch_demo.build` + `target/build.sh` (`qcc`, `mkqnximage`), and `samples/*` (real QNX 8.0 captures, 55/55 matrix pass across 9 scenarios, median 2.5 s detection on demo programs, 0 false alarms across 118–132 threads per scan).
- **Host engine (`hangwatch/`):** Strictly typed Python (`mypy --strict`), 96 pytest tests (~95% coverage), offline HTML/SVG reports, Pyodide/WASM browser analyzer, and 6-tool stdio MCP server.
- **New this hackathon:** All code was written during the submission period (repo created Dec 2026).

### Challenges we ran into & What we learned (from the QNX 8.0 target)
1. **Mutex owner lives in waiter memory, not procfs status:** `DCMD_PROC_TIDSTATUS` gives the sync address; the owner is the low 16 bits of `sync_t.__owner` from `/proc/<pid>/as` (guarded to QNX 8.0.0 by `hw_version_guard`).
2. **`pidin` reads one thread at a time:** Short waits looked like cycles (2 false alarms in our first matrix); daemon-confirmed owners now win (`trusted_owner`).
3. **Thread IDs are reused:** A thread created after an owner dies can inherit the dead TID, so only a waiter already blocked hangs forever.
4. **Stopped drivers are not "all threads STOPPED":** On `devc-ser8250` under `SIGSTOP`, the receive thread is `STOPPED` while interrupt threads stay `INTR`; the hostage rule checks whether any thread can receive or run.
5. **Stopping a server from its own shell kills it on exit:** Orphaned stopped process groups receive `SIGHUP` + `SIGCONT`; captures stop the server from a separate session.
6. **QNX prevents textbook priority inversion by default:** Servers inherit client priority unless `_NTO_CHF_FIXED_PRIORITY` is set, which is what our demo and rule target.
7. **A server with a `RECEIVE` thread is not deadlocked:** A `SEND` edge into a receiving server is a momentary wait (`has_receiver()` in `hw_graph.c`).

### What's next
- Upstream the hands-on lab (`qnx/codelabs` PR #163).
- Run the `aarch64le` build on physical Raspberry Pi 4/5 hardware (already verified on QNX 8.0 aarch64le in QEMU, `docs/evidence/AARCH64.md`).
- Integrate `hangwatch verify` into standard QNX Momentics and GitHub Actions release gates.

---

## Ordered 6-Image Gallery (`1200x800`, 3:2)

| # | Image Path | Caption |
| ---: | --- | --- |
| 1 | [`docs/img/gallery/01_live_dashboard.png`](img/gallery/01_live_dashboard.png) | Live QNX 8.0 dashboard bug phase: red IPC/mutex cycles with ELF-resolved `stats_lock` / `cfg_lock` and FIFO starvation pair. |
| 2 | [`docs/img/gallery/02_landing_hero.png`](img/gallery/02_landing_hero.png) | Real 24-process isometric QNX 8.0 capture (`samples/incident_bugs/pidin_1.txt`) zooming onto the confirmed mutex and `MsgSend` cycles. |
| 3 | [`docs/img/gallery/03_verify_diff.png`](img/gallery/03_verify_diff.png) | Before/after `hangwatch verify` CI release gate proving all critical/high hangs are FIXED with zero regressions. |
| 4 | [`docs/img/gallery/04_system_hostage.png`](img/gallery/04_system_hostage.png) | Beyond demo code: catching QNX's own `devc-ser8250` serial driver under `SIGSTOP` holding `ksh` and `sh` hostage. |
| 5 | [`docs/img/gallery/05_lint_lifecycle.png`](img/gallery/05_lint_lifecycle.png) | Full Predict → Catch → Verify lifecycle: real `hangwatch lint target/src` output, `/dev/hangwatch` confirmation, and `verify` PASS gate. |
| 6 | [`docs/img/gallery/06_matrix_build_proof.png`](img/gallery/06_matrix_build_proof.png) | 55/55 real QNX 8.0 matrix pass across 9 scenarios (0 false alarms, 2.5 s median detection) plus `qcc -Werror` x86_64/aarch64le build proof. |
