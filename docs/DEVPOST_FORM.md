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

## About the Project (~560 words, <= 900 word limit)

### Inspiration
When a real-time QNX Neutrino 8.0 system hangs in integration testing, `pidin` prints a hex
sync address and an owner thread read one thread at a time (for example,
`729109 2 system/bin/mutex_demo config_writer 10r MUTEX (0x362c41c008) 729109-03 #0`), with no
C lock name and no multi-scan persistence proof. By the time an engineer connects a debugger,
the moment has often passed or the system has been rebooted.

### What it does
**Hangwatch** closes the full **Predict → Catch → Verify** loop on unmodified QNX Neutrino 8.0:

1. **Predict in CI (`hangwatch lint`):** Scans QNX C source for lock-order inversions (`HW-L001`),
   unguarded mutual `MsgSend()` cycles (`HW-L003`), mutex-exit leaks (`HW-L002`), and
   `_NTO_CHF_FIXED_PRIORITY` channels that disable priority inheritance (`HW-L004`), outputting
   terminal tables or GitHub Code Scanning SARIF.
2. **Catch live on target (`hangwatchd`):** A small, zero-patch C resource manager running on
   QNX 8.0 scans `/proc/<pid>/as` every 1 s, re-reads `DCMD_PROC_TIDSTATUS` and the QNX
   `sync_t.__owner` word from the stuck process every scan, confirms persistent cycles across
   consecutive scans, logs structured `slog2` alerts, publishes JSON at `/dev/hangwatch`, and
   optionally triggers `tracelogger` to capture a `.kev` kernel trace for Momentics.
3. **Name the lock & explain (`hangwatch analyze` + `hangwatch dashboard`):** Resolves raw
   mutex addresses through the process's `DCMD_PROC_MAPINFO` and target ELF `.symtab` into exact
   C variable names (`stats_lock <-> cfg_lock`, `calib_lock`), renders a wait-for graph and
   logic-analyzer timeline, and streams live SSE frames.
4. **Verify the fix (`hangwatch verify`):** Diffs real BEFORE and AFTER target captures and
   gates CI (`PASS` / `BLOCKED`) across six real QNX 8.0 hang classes: IPC deadlocks, named
   mutex deadlocks, priority inversion, orphaned mutexes, hostage clients (`SIGSTOP` servers),
   and FIFO CPU starvation.
5. **Also catches a hang in a QNX system driver we did not write:** Stopping QNX's own serial
   driver `devc-ser8250` with `SIGSTOP` immediately flags the console `ksh` and an
   `echo > /dev/ser1` shell as REPLY-blocked hostage clients (`samples/incident_system_hostage`).

### How we built it
- **On-target C (`target/`):** Native QNX 8.0 resource manager (`hangwatchd`) + 6 reproducible
  bug/fix demo workloads compiled with `qcc -Wall -Wextra -Werror`.
- **Host Python engine (`hangwatch/`):** Strictly typed (`mypy --strict`), 95%+ test coverage
  (94 pytest tests), offline HTML/SVG reports, Pyodide/WASM browser analyzer, and a 6-tool
  stdio MCP server (`hangwatch mcp`) for agentic triage.
- **Tested on QNX 8.0 (QEMU x86_64):** **55/55 matrix runs passed** across 9 scenarios with
  **0 unexpected critical/high findings** (`docs/evidence/MATRIX.md`). Median detection on our
  demo programs (1 s scans × 3 confirmations) is **2.5 s** for both IPC (2.2 / 2.5 / 3.0 s) and
  mutex deadlocks (2.1 / 2.5 / 3.0 s), with **0 false alarms across 118–132 threads per scan**.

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
