# QNX Lens: Devpost submission text

**Category:** Developer Tooling & Host Tools
**Tagline:** Point it at a QNX 8.0 target; it tells you which threads are deadlocked or starved, and how to fix it.
**Built with:** QNX SDP 8.0, qcc, mkqnximage, QEMU, Python, paramiko, pyelftools, Typer, Rich, Gemini API (optional)

---

## Inspiration
In automotive and robotics software the bugs that hurt most are not crashes. They are threads that silently stop making progress: two services that each `MsgSend()` to the other and wait forever, or a high-priority task that starves a control loop until it misses every deadline. QNX gives you the raw truth to diagnose this (`pidin` thread states with the pid each thread is blocked on, `hogs`, `slog2`), but turning that text into a diagnosis takes an expert and time you don't have at 2 a.m. before a vehicle test. We wanted a tool that reads QNX the way a senior QNX engineer would, and explains it to everyone else.

## What it does
QNX Lens connects to a QNX 8.0 target over SSH (or reads saved captures), collects `pidin`, `hogs`, `slog2info`, `pidin info` and the image buildfiles, and:
- **Finds message-passing deadlocks.** It builds a wait-for graph from threads in `SEND`/`REPLY` state and the pid they are blocked on, and reports every cycle. Normal clientâ†’server chains are not flagged.
- **Finds priority starvation.** A thread stuck `READY` at a low priority while a higher-priority thread of a process using a full CPU is `RUNNING`, confirmed by deadline-miss lines in `slog2`.
- **Finds CPU hogs, log storms and error messages.**
- **Checks the image buildfile.** It reads `DT_NEEDED` from your QNX ELF binaries and flags any shared library missing from the buildfiles, before you flash the image.
- **Explains it.** Every finding has the evidence, a plain-English explanation and a concrete fix (QNX API, scheduling or buildfile line). With an API key, an LLM writes a short root-cause summary; with no key it still gives a complete offline report.
- **Reports** in the terminal and as a single offline HTML dashboard: finding cards, the wait-for graph drawn as SVG, the thread table and a `slog2` timeline.

## How we built it
- **Target side (C on QNX 8.0):** two deliberately broken programs built with `qcc` (`-Vgcc_ntox86_64`). `deadlock_demo` uses raw QNX message passing (`ChannelCreate`, `ConnectAttach`, `MsgSend`, `MsgReceive`); two instances each send before receiving, so both block in `SEND` on each other. `hog_demo` pins a `SCHED_FIFO` priority-60 "telemetry" thread and a `SCHED_RR` priority-10 `sensor_loop` to CPU 1 with `ThreadCtl(_NTO_TCTL_RUNMASK)`; the control loop logs its deadline misses to `slog2`. Both are added to the image with a buildfile snippet and booted in QEMU with `mkqnximage`.
- **Real data:** every sample in the repo was captured from that QEMU target, both healthy and with the bugs running, and the test suite runs against those real files.
- **Host side (Python):** fixed-column parsers for QNX output, a rule engine, an optional LLM layer (Gemini or any OpenAI-compatible endpoint), and Rich/HTML reports. Tests run fully offline, with code-quality gates (ruff, mypy strict, coverage) in GitHub Actions.

## Challenges we ran into
- Setting up QNX 8.0 from zero: licence, SDP install, QEMU networking. On WSL2 the default bridge had no DHCP, so we used libvirt's `virbr0` and a static target IP.
- `pidin` columns are fixed-width and names contain spaces, so we parse by header positions, not by splitting on whitespace.
- **Avoiding false alarms.** A thread `REPLY`-blocked on a driver is normal on QNX, so only real cycles count as deadlocks. The healthy capture is a test that must produce zero serious findings.
- Making the starvation demo safe: pinning both threads to one CPU keeps the target (and SSH) responsive while the control loop starves.
- QNX priority inheritance means the textbook "priority inversion" demo mostly doesn't happen on QNX, so we demonstrate the failure modes that do: send cycles and plain starvation.

## Accomplishments that we're proud of
- Both bugs reproduce deterministically on a real QNX 8.0 target, and QNX Lens pinpoints them: the two deadlocked pids, the starved thread by name, the hog at about one full CPU, and the 950 ms deadline misses.
- Zero serious findings on the healthy capture.
- It works without an API key, so any judge or teammate can run it in a minute from the shipped captures.

## What we learned
- How QNX's message-passing states (`SEND`, `RECEIVE`, `REPLY`) map onto a wait-for graph, and why client-server hierarchies avoid deadlock by design.
- How `SCHED_FIFO`/`SCHED_RR`, priorities and runmasks interact, and why a "slightly too high" priority can quietly break a control loop.
- How to build and boot custom QNX images with `mkqnximage`, buildfiles and `qcc`.

## What's next for QNX Lens
- Multiple snapshots over time to measure how long each thread has been blocked.
- Mutex and condvar deadlocks (`MUTEX`/`CONDVAR` states with owner threads).
- Tracelogger (`kev`) import for exact event timelines.
- A `SCHED_SPORADIC` budget suggestion for starved control loops (adaptive partitioning is discontinued in QNX 8.0).
- A CI mode for automotive and robotics teams: run QNX Lens against a test rig after every build and fail the pipeline on a critical finding (the CLI already exits non-zero).

## Where to find the QNX connection
See the README section "Where to find the QNX connection": `target/src/deadlock_demo.c`, `target/src/hog_demo.c`, `target/qnxlens_demo.build`, `target/build.sh` (qcc), `target/rebuild_vm.sh` (mkqnximage), `qnx_lens/parsers/` (pidin, hogs, slog2info, buildfile, ELF), `qnx_lens/rules/`, and the real QNX 8.0 captures in `samples/`.

## Build and run
QNX SDP 8.0 Â· target: QEMU x86_64 (mkqnximage) Â· toolchain: qcc (gcc_ntox86_64) from SDP 8.0 Â· host: Windows 11 + WSL2 Ubuntu 24.04. Step-by-step instructions are in the README.
