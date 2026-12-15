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
- **GitHub Repository:** `https://github.com/4akhilch-cmd/hangwatch`
- **QNX Codelabs PR:** `https://github.com/qnx/codelabs/pull/163`

## Video Demo URL

`VIDEO_URL_TODO` (script ready in [`docs/VIDEO_SCRIPT.md`](VIDEO_SCRIPT.md))

---

## About the Project (~760 words, <= 900 word limit)

### Inspiration — Why it matters on QNX
- **The failure mode in QNX markets is a stall, not a crash.** In a vehicle ECU, an infusion
  pump, or a robot controller, a deadlocked service keeps its process alive and stops answering.
  A watchdog resets the board, the field log says "watchdog reset", and the evidence is gone.
  Hangwatch confirms the cycle on the target within seconds and freezes a hash-manifested bundle
  (and, with `-t`, a kernel trace) before anything resets.
- **On a microkernel a hang usually spans processes.** Drivers, file systems, and the network
  stack are separate processes reached with `MsgSend()`, so a hang is often a cycle across
  several of them that no single-process debugger shows. `pidin` prints a hex sync address and
  an owner thread read one thread at a time (`729109 2 system/bin/mutex_demo config_writer 10r
  MUTEX (0x362c41c008) 729109-03 #0`), with no C lock name and no multi-scan persistence proof.
- **Real-time behaviour makes hangs deterministic, so they can be gated.** Fixed priorities,
  priority inheritance, and synchronous message passing mean the same bug hangs the same way
  every run (55/55 in our matrix), making CI release gates practical.
- **Who uses it:** QNX application and middleware teams in automotive, medical, industrial, and
  robotics who debug "it froze once in the field" reports, and CI owners who want hang
  regressions to fail a build. Safety processes such as ISO 26262 and IEC 62304 expect evidence
  that a defect was fixed and verified; Hangwatch produces that kind of before/after evidence
  (it is not a certified tool).

### What it does
**Hangwatch** closes the **Predict → Catch → Verify** loop on unmodified QNX Neutrino 8.0:

1. **Predict in CI (`hangwatch lint`):** Scans QNX C source for lock-order inversions (`HW-L001`),
   mutex-exit leaks (`HW-L002`), unguarded mutual `MsgSend()` cycles (`HW-L003`), and
   `_NTO_CHF_FIXED_PRIORITY` channels (`HW-L004`), outputting terminal tables or SARIF.
2. **Catch live on target (`hangwatchd`):** A zero-patch C resource manager scans `/proc` every
   1 s, re-reads `DCMD_PROC_TIDSTATUS` and `sync_t.__owner` from `/proc/<pid>/as`, maps sync
   addresses via `/proc/<pid>/pmap`, confirms persistent cycles, logs `slog2` alerts, publishes
   JSON at `/dev/hangwatch`, and optionally triggers `tracelogger` (`.kev` trace for Momentics).
3. **Name the lock & explain (`hangwatch analyze` + `hangwatch dashboard`):** Resolves `/proc/<pid>/pmap`
   offsets against target ELF `.symtab` into exact C names (`stats_lock <-> cfg_lock`, `calib_lock`),
   renders a wait-for graph and logic-analyzer timeline, and streams live SSE frames.
4. **Verify the fix (`hangwatch verify`):** Diffs real BEFORE and AFTER target captures across
   six hang classes (IPC deadlock, named mutex deadlock, priority inversion, orphaned mutex,
   hostage client, FIFO CPU starvation).
5. **Also catches a hang in a QNX system driver we did not write:** Stopping QNX's `devc-ser8250`
   with `SIGSTOP` flags `ksh` and `echo > /dev/ser1` as hostage clients
   (`samples/incident_system_hostage`).

### Where QNX is used (files, functions & real output)
- `target/hangwatchd/hangwatchd.c`: `resmgr_attach("/dev/hangwatch")`, `dispatch_create` /
  `dispatch_block` / `dispatch_handler`, `start_trace()` (spawns `tracelogger`), `start_recovery()`, `slog2f()`.
- `target/hangwatchd/hw_scan.c`: `devctl(DCMD_PROC_TIDSTATUS)`, `read_mutex_owner()` (reads
  `sync_t.__owner` from `/proc/<pid>/as`), `locate_sync()` (parses `/proc/<pid>/pmap` CSV).
- `target/hangwatchd/hw_safety.c`: `procmgr_ability()` least-privilege drop and `uname()` QNX 8.0 guard.
- `target/hangwatchd/hw_graph.c`: system-wide `SEND`/`REPLY`/`MUTEX` wait-for cycle and starvation detection.
- `target/hangwatch_demo.build` + `target/build.sh`: `qcc` cross-compilation (`-Wall -Wextra -Werror`) and `mkqnximage`.
- `samples/*`: real QNX 8.0 (QEMU x86_64) captures across all 6 hang classes + `samples/incident_system_hostage` + 55-run matrix (`docs/evidence/MATRIX.md`).

### How we built it & measured results
- **Tested on QNX 8.0 (QEMU x86_64):** **55/55 matrix runs passed** across 9 scenarios with
  **0 unexpected critical/high findings**. Median detection on our demo programs (1 s scans × 3
  confirmations): **2.5 s** for IPC (2.2 / 2.5 / 3.0 s) and mutex deadlocks (2.1 / 2.5 / 3.0 s),
  with **0 false alarms across 118–132 threads per scan**.
- **Host engine (`hangwatch/`):** Strictly typed Python (`mypy --strict`), 94 pytest tests (95%+
  coverage), offline HTML/SVG reports, Pyodide/WASM browser analyzer, and 6-tool stdio MCP server.
- **New this hackathon:** All code was written during the submission period (repository created Dec 2026).

### What's next
- Upstream the hands-on lab (`qnx/codelabs` PR #163).
- Add arm64 (Raspberry Pi 4) prebuilt target binaries alongside x86_64.
- Integrate `hangwatch verify` into standard QNX Momentics and GitHub Actions release gates.

---

## Ordered 6-Image Gallery (`1200x800`, 3:2)

| # | Image Path | Caption |
| ---: | --- | --- |
| 1 | [`docs/img/gallery/01_live_dashboard.png`](img/gallery/01_live_dashboard.png) | Live 60 s QNX 8.0 replay: FIG. 1 named-mutex cycle drawing, instrument readouts, and FIG. 2 Saleae-style logic-analyzer timeline with A/B cursors. |
| 2 | [`docs/img/gallery/02_incident_report.png`](img/gallery/02_incident_report.png) | Single-file offline HTML incident datasheet showing IPC deadlock, ELF-resolved `stats_lock <-> cfg_lock` mutex cycle, and FIFO CPU starvation. |
| 3 | [`docs/img/gallery/03_verify_diff.png`](img/gallery/03_verify_diff.png) | Before/after `hangwatch verify` CI release gate proving all critical/high hangs are FIXED with zero regressions. |
| 4 | [`docs/img/gallery/04_landing_datasheet.png`](img/gallery/04_landing_datasheet.png) | Hangwatch engineering datasheet: 55/55 real QNX 8.0 matrix proof, raw `pidin` vs. ELF symbol callout, and Predict -> Catch -> Prove lifecycle. |
| 5 | [`docs/img/gallery/05_orphan_mutex.png`](img/gallery/05_orphan_mutex.png) | Orphaned mutex detection: dashed box identifies exited owner TID holding `calib_lock` after an early-return leak. |
| 6 | [`docs/img/gallery/06_browser_analyzer.png`](img/gallery/06_browser_analyzer.png) | 100% local in-browser QNX 8.0 analyzer powered by Pyodide WebAssembly — paste `pidin` or drop capture files with zero server uploads. |
