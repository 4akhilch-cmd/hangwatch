# Hangwatch — Devpost Submission

**Category:** Developer Tooling & Host Tools
**Tagline:** Catches QNX 8.0 hangs live, explains them, and verifies the fix on a real QNX 8.0 target (QEMU x86_64, built with `mkqnximage`) — every critical/high finding of the bug capture is gone in the fixed capture and nothing new appears.
**Scope:** Detects IPC and mutex cycles, orphaned mutexes, starvation, priority inversion and hostage servers. Out of scope: resource-manager-internal and kernel hangs.
**Repository:** https://github.com/4akhilch-cmd/hangwatch (`python scripts/judge.py`)
**Video:** VIDEO_URL

![Hangwatch live dashboard replay (bug -> fixed on QNX 8.0)](img/hero.gif)

| See it | Link | What you see in 30 s |
|---|---|---|
| **Live replay** | https://4akhilch-cmd.github.io/hangwatch/live.html | Animated wait-for graph (`stats_lock` / `cfg_lock`), thread swimlanes, and bug -> fixed transition |
| **In-browser analyzer** | https://4akhilch-cmd.github.io/hangwatch/app.html | Python engine in Pyodide on real QNX 8.0 captures or your own pasted `pidin` (nothing uploaded) |
| **Proof (55/55)** | [`evidence/MATRIX.md`](evidence/MATRIX.md) | 55 runs across 9 scenarios on a full running QNX 8.0 system: 55/55 pass, 0 unexpected critical/high |

---

## Inspiration
In automotive and robotics software, the worst bugs don't crash. Two services `MsgSend()` to each other and wait forever. Two threads lock two mutexes in opposite order. A thread exits on an error path still holding a lock, leaving its peers stuck with no cycle at all. A high-priority job quietly starves a 10 ms control loop. The target still answers `ping`, yet nothing moves. QNX exposes the truth through procfs and `pidin`, but on a test rig at 2 a.m. nobody has time to trace thread states by hand before the bench is rebooted. We built Hangwatch to catch hangs live on QNX 8.0, freeze hash-manifested (SHA-256) evidence, name the exact lock and root cause, and verify the fix on the target.

## What it does
Hangwatch has two halves:

- **`hangwatchd` (on-target QNX 8.0 resource manager — authoritative):** Every second it scans `/proc` with `devctl(DCMD_PROC_TIDSTATUS)`, reads each contended pthread mutex's owner from `/proc/<pid>/as`, maps the mutex address to an object offset via `/proc/<pid>/pmap`, checks `owner_alive` for orphaned locks, and tracks `READY` threads making no `sutime` progress. After 3 consecutive scans it confirms the hang in `slog2`, serves JSON on `/dev/hangwatch`, and (with `-t`) triggers `tracelogger` to capture a `.kev` kernel trace for Momentics System Profiler. Without the daemon, `pidin`-only mode runs as a fallback (best-effort, no daemon): `pidin` reads threads one at a time, so a short wait can look like a cycle; daemon-confirmed owners win.
- **`hangwatch` (host CLI & browser engine):**
  - `watch --host IP`: live SSH dashboard that freezes a hash-manifested (SHA-256) incident bundle (`pidin`, `/dev/hangwatch`, `hogs`, `slog2`, buildfiles, `kernel.kev`, HTML report, `MANIFEST.sha256`).
  - `lint`: a fast pre-flight check for 4 known QNX hang patterns in C source code before flashing (`docs/lint.md` documents its limits).
  - `analyze`: detects 6 hang classes with bug+fix captures — IPC deadlocks, mutex deadlocks, orphaned mutexes, priority inversions, hostage clients (blocked on `STOPPED` servers), and CPU starvation — plus server saturation, buildfile boot races (`waitfor`), and missing ELF `DT_NEEDED` libraries. Resolves mutex names (`stats_lock`, `cfg_lock`, `calib_lock`) from ELF symbols, cites exact `file:line` evidence, and outputs deterministic QNX 8.0 fixes (Hangwatch does not depend on adaptive partitioning) plus optional Gemini/OpenAI explanations with the same report structure offline (templates, no network).
  - `verify BEFORE AFTER`: verifies the fix by diffing incident vs. fixed captures.
  - `check --fail-on high --sarif --markdown`: CI release gate and reusable GitHub Action.
  - `mcp`: stdio MCP server (`snapshot`, `analyze`, `explain`, `verify`, `lint`, `doctor`) for coding agents — see the real end-to-end agent transcript in [`AGENT_DEMO.md`](AGENT_DEMO.md) — plus an offline-after-load Pyodide web app (`docs/app.html`).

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
- **55 runs across 9 scenarios on a full running QNX 8.0 system, 55/55 pass, 0 unexpected critical/high findings** (`docs/evidence/MATRIX.md`). Measured on our demo programs from the second `MsgSend()` (IPC) or `mutex_demo running` + 200 ms (mutex) to `hangwatchd`'s `HANG ... confirmed` line (best case on a 2-vCPU QEMU target, 1 s scans x 3 confirmations; not a field SLA): IPC 2.2 / 2.5 / 3.0 s, mutex 2.1 / 2.5 / 3.0 s (min / median / max). Hangwatch measures only its own demo programs; no QNX performance evaluation is published.
- **Names the exact mutex from ELF symbols** (`config_writer waits for stats_lock (mutex_demo+0x2008)` and `control_loop waits for calib_lock, owner tid 3 exited`) and triggers `tracelogger` on hang confirmation so you can open the trace in Momentics System Profiler.
- **Zero-setup verification:** `python scripts/judge.py` runs every gate (95 pytest tests, Python engine coverage ~95%; C daemon tested on the target by the matrix) and verifies all 4 bug/fix pairs offline; `docs/app.html` runs the Python engine in the browser with no uploads.
- Codelab submitted to `qnx/codelabs` ([PR #163](https://github.com/qnx/codelabs/pull/163)).

## What we learned
- How QNX 8.0 `SEND`/`REPLY`/`MUTEX` kernel states, `sync_t.__owner`, `/proc/<pid>/pmap`, and priority inheritance behave under real workloads.
- Writing a QNX resource manager, building custom QEMU images with `mkqnximage`, and sanitizing published outputs to respect the QNX non-commercial licence.

## Safety & Limitations
For development and test targets (not production as is): `hangwatchd` is strictly read-only (`O_RDONLY` on `/proc/<pid>/as` and `/proc/<pid>/pmap`), guards `sync_t.__owner & 0xffff` behind a QNX 8.0 `uname()` check (`hw_version_guard()`), and drops unused root abilities with `procmgr_ability()` (`hw_drop_abilities()`). `/dev/hangwatch` is unauthenticated (`0444`). Full details and blind spots (condvars/semaphores, tid reuse, `pidin`-only races, optional `-x` recovery hook): [`SAFETY.md`](SAFETY.md).

## What's next for Hangwatch
- Run `hangwatchd` under a least-privilege QNX `secpol` security policy.
- Detect condvar and `pthread_join` wait cycles.
- Run the `aarch64le` build on physical Raspberry Pi 4/5 hardware (already verified on QNX 8.0 aarch64le in QEMU, `docs/evidence/AARCH64.md`).

## Built with
QNX SDP 8.0, qcc, mkqnximage, QEMU, C (QNX resource manager, procfs, slog2, tracelogger), Python, paramiko, pyelftools, Typer, Rich, Pyodide (WebAssembly), SARIF, MCP, GitHub Actions, Gemini API (optional).
