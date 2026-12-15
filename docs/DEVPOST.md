# Hangwatch — Devpost Submission

**Category:** Developer Tooling & Host Tools
**Tagline:** Catches QNX 8.0 hangs live, explains them, and proves the fix on the real target.
**Live demo & browser app:** https://4akhilch-cmd.github.io/hangwatch/ · https://4akhilch-cmd.github.io/hangwatch/app.html
**Repository:** https://github.com/4akhilch-cmd/hangwatch (`python scripts/judge.py`)
**Video:** VIDEO_URL

---

## Inspiration
In automotive and robotics software, the worst bugs don't crash. Two services `MsgSend()` to each other and wait forever. Two threads lock two mutexes in opposite order. A thread exits on an error path still holding a lock, leaving its peers stuck with no cycle at all. A high-priority job quietly starves a 10 ms control loop. The target still answers `ping`, yet nothing moves. QNX exposes the truth through procfs and `pidin`, but on a test rig at 2 a.m. nobody has time to trace thread states by hand before the bench is rebooted. We built Hangwatch to catch hangs live on QNX 8.0, freeze tamper-evident evidence, name the exact lock and root cause, and prove the fix on the real target.

## What it does
Hangwatch has two halves:

- **`hangwatchd` (on-target QNX 8.0 resource manager):** Every second it scans `/proc` with `devctl(DCMD_PROC_TIDSTATUS)`, reads each contended pthread mutex's owner from `/proc/<pid>/as`, maps the mutex address to an object offset via `/proc/<pid>/pmap`, checks `owner_alive` for orphaned locks, and tracks `READY` threads making no `sutime` progress. After 3 consecutive scans it confirms the hang in `slog2`, serves JSON on `/dev/hangwatch`, and (with `-t`) triggers `tracelogger` to capture a `.kev` kernel trace for Momentics System Profiler.
- **`hangwatch` (host CLI & browser engine):**
  - `watch --host IP`: live SSH dashboard that freezes an incident bundle (`pidin`, `/dev/hangwatch`, `hogs`, `slog2`, buildfiles, `kernel.kev`, HTML report, `MANIFEST.sha256`).
  - `analyze`: detects 6 real hang classes — IPC deadlocks, mutex deadlocks, orphaned mutexes, priority inversions, hostage clients (blocked on `STOPPED` servers), and CPU starvation — plus server saturation, buildfile boot races (`waitfor`), and missing ELF `DT_NEEDED` libraries. Resolves mutex names (`stats_lock`, `cfg_lock`, `calib_lock`) from ELF symbols, cites exact `file:line` evidence, and outputs deterministic QNX 8.0 fixes (no discontinued APS) plus optional Gemini/OpenAI explanations.
  - `verify BEFORE AFTER`: proves the fix by diffing incident vs. fixed captures.
  - `check --fail-on high --sarif --markdown`: CI release gate and reusable GitHub Action.
  - `mcp`: stdio MCP server for coding agents, plus an offline-after-load Pyodide web app (`docs/app.html`).

## How we built it
- **Target (C, QNX SDP 8.0, `qcc -Vgcc_ntox86_64 -Wall -Wextra -Werror`):** `hangwatchd` uses `resmgr_attach("/dev/hangwatch")`, `iofunc`, a dispatch loop, and a scanner thread walking `/proc/<pid>/ctl`, `/proc/<pid>/as`, and `/proc/<pid>/pmap`. Five demo programs (`deadlock_demo`, `mutex_demo`, `hog_demo`, `inversion_demo`, `orphan_demo`) plus fixed builds under `/system/bin/fixed/` are packaged into a `mkqnximage` QEMU x86_64 image.
- **Host (Python):** Fixed-column parsers for `pidin`, `hogs`, `slog2info`, `pidin info`, `.build` files, ELF binaries (`pyelftools` + stdlib fallback for Pyodide), and `/dev/hangwatch` JSON; a deterministic rule engine with multi-snapshot persistence and blame chains; offline single-file HTML/SVG reports; SARIF 2.1.0; and an MCP server.

## Challenges we ran into
- **Decoding QNX 8.0 mutex owner bits:** `pidin` prints `MUTEX` without exposing the lock's variable name, and procfs gives only the mutex virtual address. Reading `sync_t` from `/proc/<pid>/as` revealed that QNX 8.0 packs waiter flags in the upper bits and the owner thread ID in the low 16 bits (`__owner & 0xffff`).
- **Non-atomic `pidin` snapshots creating false mutex cycles:** `pidin` reads threads sequentially, so a fast lock handoff can look like a 2-thread cycle in a single snapshot. We trust `hangwatchd`'s procfs owner reads over `pidin` and require multi-snapshot persistence.
- **Thread-ID reuse hiding an orphaned mutex:** When a thread exits holding a mutex, QNX can recycle its tid quickly. Checking `owner_alive` directly in `hangwatchd` (`hw_json.c`) during the same scan catches exited owners before a new thread reuses the tid.
- **Stopped process group killed by `SIGHUP`:** When building the hostage scenario (`SIGSTOP` on a peer holding a `REPLY`-blocked client), stopping the peer from the same shell that launched it left an orphaned stopped process group, so the kernel sent `SIGHUP` and killed it. Sending `SIGSTOP` from a separate session kept the peer frozen in `STOPPED` state.
- **Priority inheritance making textbook inversion impossible:** QNX servers inherit client priority by default. We demonstrated the real failure mode — channels created with `_NTO_CHF_FIXED_PRIORITY` — and verified that removing the flag restores inheritance (`actuator_srv` boosted from `10r` to `40r`).

## Accomplishments that we're proud of
- **45 live runs on QNX 8.0, 45/45 pass, 0 unexpected critical/high findings** across 7 scenarios (`docs/evidence/MATRIX.md`), with 2.1–3.0 s detection latency (min/median/max: IPC 2.2/2.5/3.0 s, mutex 2.1/2.5/3.0 s).
- **Names the exact mutex from ELF symbols** (`config_writer waits for stats_lock (mutex_demo+0x2008)` and `control_loop waits for calib_lock, owner tid 3 exited`) and triggers `tracelogger` on hang confirmation.
- **Zero-setup verification:** `python scripts/judge.py` runs every gate and verifies all 4 bug/fix pairs offline; `docs/app.html` runs the real Python engine in the browser with no uploads.
- Published QNX codelab submission ([qnx/codelabs#163](https://github.com/qnx/codelabs/pull/163)).

## What we learned
- How QNX 8.0 `SEND`/`REPLY`/`MUTEX` kernel states, `sync_t.__owner`, `/proc/<pid>/pmap`, and priority inheritance behave under real workloads.
- Writing a QNX resource manager, building custom QEMU images with `mkqnximage`, and sanitizing published outputs to respect the QNX non-commercial licence.

## What's next for Hangwatch
- Run `hangwatchd` under a least-privilege QNX `secpol` security policy.
- Detect condvar and `pthread_join` wait cycles.
- Test and ship prebuilt images for Raspberry Pi 4/5 targets.

## Built with
QNX SDP 8.0, qcc, mkqnximage, QEMU, C (QNX resource manager, procfs, slog2, tracelogger), Python, paramiko, pyelftools, Typer, Rich, Pyodide (WebAssembly), SARIF, MCP, GitHub Actions, Gemini API (optional).
