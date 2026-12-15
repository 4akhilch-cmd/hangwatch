# Hangwatch: Devpost submission text

**Category:** Developer Tooling & Host Tools
**Tagline:** Catches QNX 8.0 hangs live, explains them, and proves the fix on the real target.
**Built with:** QNX SDP 8.0, qcc, mkqnximage, QEMU, C (QNX resource manager, procfs), Python, paramiko, pyelftools, Typer, Rich, MCP, Gemini API (optional)
**Try it:** live report https://4akhilch-cmd.github.io/hangwatch/ · repo https://github.com/4akhilch-cmd/hangwatch (`python scripts/judge.py`)

---

## Inspiration
In automotive and robotics software the bugs that hurt most don't crash. Two services each `MsgSend()` to the other and wait forever. Two threads take the same two mutexes in opposite order. A "slightly too high" priority job starves a 10 ms control loop. The system looks alive and nothing moves. QNX exposes the truth (thread states, who is blocked on whom), but on a test rig at 2 a.m. nobody has time to read `pidin` like a kernel engineer, and by the time someone attaches a tracer the rig has been rebooted. We wanted a watchdog that catches the hang the moment it happens, keeps the evidence, says exactly what is wrong, and then proves the fix.

## What it does
Hangwatch has two halves.

**`hangwatchd` runs on the QNX target.** It's a resource manager. Once a second it reads every thread's state through procfs (`devctl(DCMD_PROC_TIDSTATUS)`), and for every thread blocked on a pthread mutex it reads the mutex's owner straight from the blocked process's memory (`/proc/<pid>/as`). From that it builds two wait-for graphs, IPC (SEND/REPLY to process) and mutex (thread to owner thread), and finds cycles. A cycle seen in 3 consecutive scans is a confirmed hang: it's logged to `slog2` and served as JSON at `/dev/hangwatch`. It also tracks threads that stay READY without getting CPU time (starvation).

**`hangwatch` runs on the developer's machine.**
- `watch` polls the target over SSH and shows a live table. When a critical finding persists it **freezes an incident bundle**: every snapshot, logs, buildfiles, findings, an HTML report, and a SHA-256 manifest, so the evidence survives the reboot.
- `analyze` explains each finding with evidence lines, a **blame chain** to the root blocker, persistence ("3/3 snapshots", "19 daemon scans") and a concrete QNX 8.0 fix: lock order, a `MsgReceive` worker thread, `_NTO_TIMEOUT_SEND/REPLY`, priority, `SCHED_SPORADIC`, runmask. It never suggests adaptive partitioning, which was discontinued in 8.0. Optional AI incident report (Gemini or any OpenAI-compatible endpoint): manager summary, single root cause, ordered fix plan, what to capture next. Same four sections offline.
- `verify BEFORE AFTER` **proves the fix on the real target**: the same programs rebuilt with the fix, captured again, diffed rule by rule. On our QNX 8.0 capture: IPC deadlock, mutex deadlock, starvation, CPU hog all FIXED, 0 new.
- `check --fail-on high` is a CI gate for QEMU or hardware-in-the-loop jobs.
- `mcp` is an MCP server, plus an agent skill, so a coding agent on a QNX dev desktop can ask the target why it's stuck.
- It also checks image buildfiles against the `DT_NEEDED` libraries of your QNX ELF binaries.

## How we built it
- **Target (C, QNX 8.0, `qcc -Vgcc_ntox86_64 -Werror`):**
  - `hangwatchd` is a classic resource manager: `resmgr_attach`, an `iofunc` read handler and a `dispatch` loop. A scanner thread walks `/proc` with `DCMD_PROC_TIDSTATUS` and `DCMD_PROC_THREADCTL` (thread names) and runs the cycle detection.
  - Three deliberately broken programs, each with a fixed build:
    - a message-passing deadlock (`ChannelCreate`, `ConnectAttach`, `MsgSend` before `MsgReceive`; the fix adds a server thread)
    - an ABBA mutex deadlock (the fix uses one lock order)
    - a `SCHED_FIFO` 60 job starving a `SCHED_RR` 10 control loop pinned to the same CPU with `ThreadCtl(_NTO_TCTL_RUNMASK)` (the fix: lower priority, other CPU, batches)
  - A buildfile puts it all in a QEMU image made with `mkqnximage`. The fixed builds keep the same names under `/system/bin/fixed/`, so before/after compares like with like.
- **Host (Python):**
  - fixed-column parsers for `pidin`, `hogs`, `slog2info`, `pidin info` and buildfiles, plus the daemon JSON, laid over the full `pidin` table
  - a rule engine with persistence and blame chains, the incident bundler, verify/check, Rich + single-file HTML reports, and a stdlib MCP server
- **Real data only.** Every sample in the repo was captured from the QNX 8.0 target (incident, fixed, healthy). The test suite and `scripts/judge.py` run against them offline.
- **Quality gates:** ruff, `mypy --strict`, pytest with coverage ~96%, and GitHub Actions on Linux and Windows.

## Challenges we ran into
- **Finding the mutex owner.**
  - `pidin` only says `MUTEX`. The procfs thread status gives the address of the mutex, not its owner.
  - `hangwatchd` reads the `sync_t` at that address from the blocked process's address space.
  - On QNX 8.0 the owner word carries a waiting flag and an id in the high bits and the thread id in the low 16. We worked that out from live data on the target.
- **No false alarms:**
  - A thread REPLY-blocked on a driver is normal on QNX, so only real cycles count.
  - A thread seen once is "transient" and is downgraded.
  - The daemon lists only blocked threads, so we lay its rows over the full `pidin` table. Otherwise starvation (which needs the RUNNING hog) disappears.
- **Priority inversion is mostly impossible on QNX**, because a server inherits its client's priority. We show the case that still happens: a channel created with `_NTO_CHF_FIXED_PRIORITY`. In the bug capture `brake_ctl` (FIFO 40) waits REPLY-blocked on `actuator_srv` stuck READY at 10 while a FIFO 20 job runs; with `ChannelCreate(0)` the capture shows the server running at 40.
- **The licence.** The QNX non-commercial licence does not allow publishing performance evaluations of QNX software, so a sanitiser keeps only our own programs' rows in the published `hogs` and `slog2` data.
- **Setup from zero:** licence, SDP install, and QEMU networking on WSL2 (libvirt bridge, static IP).

## Accomplishments that we're proud of
- `hangwatchd` confirmed the IPC deadlock 2.1-2.4 s and the mutex deadlock 2.2-2.9 s after they formed (two runs, our own demo programs, from slog2 timestamps).
- **50 live runs on the real target, 50/50 pass, 0 unexpected critical/high findings**: every bug scenario caught every time, every fixed and healthy run clean (`docs/evidence/MATRIX.md`).
- A third hang class with **no cycle**: a mutex whose owner thread exited on an error path (`orphan_demo`). A deadlock search can't see it; Hangwatch reports `control_loop waits for calib_lock, owner tid 3 exited`.
- It **names the mutex**: the daemon finds the blocked mutex in `/proc/<pid>/pmap` and the host resolves it from the program's ELF symbols, so the report says `config_writer waits for stats_lock (mutex_demo+0x2008), held by stats_reporter`. `pidin` only says `MUTEX`.
- On a real QNX 8.0 target, `hangwatchd` confirms both deadlocks (seen in up to 17 and 20 consecutive scans) and the starved control loop. `hangwatch watch` freezes the incident bundle live over SSH, and `verify` shows all of them fixed by the corrected builds, with 0 new issues.
- Mutex deadlocks are found from the owner read out of the stuck process, not guessed.
- Anyone can check it in 30 seconds without QNX: the live report on GitHub Pages, Codespaces, or `python scripts/judge.py`.

## What we learned
- How QNX's message-passing states map onto a wait-for graph, and why client/server hierarchies avoid deadlock by design.
- How to write a QNX resource manager and use procfs `devctl`s to inspect other processes.
- How `SCHED_FIFO`/`SCHED_RR`, priorities and runmasks interact on SMP.
- How to build and boot custom images with `mkqnximage`, buildfiles and `qcc`.

## What's next for Hangwatch
- Run `hangwatchd` under a `secpol` security policy with only the procfs abilities it needs.
- Condvar and `pthread_join` chains as findings.
- A Raspberry Pi 4/5 target.
- A tracelogger capture triggered automatically when a hang is confirmed, so the kernel trace starts at the right moment.

## Where to find the QNX connection
- On-target resource manager: `target/hangwatchd/hangwatchd.c` (`resmgr_attach("/dev/hangwatch")`, iofunc read, dispatch loop, slog2 alerts)
- procfs scan: `target/hangwatchd/hw_scan.c` (`DCMD_PROC_TIDSTATUS`, `DCMD_PROC_THREADCTL`, mutex owner from `/proc/<pid>/as`)
- Cycle detection: `target/hangwatchd/hw_graph.c`
- Demos with fixed builds: `target/src/*.c`
- Buildfile: `target/hangwatch_demo.build`
- qcc and mkqnximage scripts: `target/build.sh`, `target/rebuild_vm.sh`, `target/run_demo.sh`
- Real QNX 8.0 captures: `samples/incident_bugs`, `samples/incident_fixed`
- Video: 0:20–1:30 shows the target running in QEMU, `cat /dev/hangwatch` and the slog2 HANG alert.

## Build and run
QNX SDP 8.0 · target: QEMU x86_64 (mkqnximage) · toolchain: qcc (gcc_ntox86_64) from SDP 8.0 · host: Windows 11 + WSL2 Ubuntu 24.04. Step-by-step instructions are in the README.
