# Hangwatch

**Catches QNX 8.0 hangs live, explains them, and verifies the fix on a real QNX 8.0 target (QEMU x86_64, built with `mkqnximage`; also run on QNX 8.0 aarch64le, see [`docs/evidence/AARCH64.md`](docs/evidence/AARCH64.md))** — every critical/high finding of the bug capture is gone in the fixed capture and nothing new appears.

![Hangwatch live dashboard replay (bug -> fixed on QNX 8.0)](docs/img/hero.gif)

| See it | Link | What you see in 30 s |
|---|---|---|
| **Live replay** | [4akhilch-cmd.github.io/hangwatch/live.html](https://4akhilch-cmd.github.io/hangwatch/live.html) | Animated wait-for graph (`stats_lock` / `cfg_lock`), thread swimlanes, and bug -> fixed transition |
| **In-browser analyzer** | [4akhilch-cmd.github.io/hangwatch/app.html](https://4akhilch-cmd.github.io/hangwatch/app.html) | Real Python engine in Pyodide on bundled QNX 8.0 captures or your own pasted `pidin` (nothing uploaded) |
| **Proof (55/55)** | [`docs/evidence/MATRIX.md`](docs/evidence/MATRIX.md) | 55 runs across 9 scenarios on a full running QNX 8.0 system: 55/55 pass, 0 unexpected critical/high |
| **Install it** | [Release v1.0.0](https://github.com/4akhilch-cmd/hangwatch/releases/tag/v1.0.0) | Prebuilt `hangwatchd` binaries (`x86_64` + `aarch64le`) + `pip install git+https://github.com/4akhilch-cmd/hangwatch.git` |

Detects IPC and mutex cycles, orphaned mutexes, starvation, priority inversion and hostage servers. Out of scope: resource-manager-internal and kernel hangs.

[![CI](https://github.com/4akhilch-cmd/hangwatch/actions/workflows/ci.yml/badge.svg)](https://github.com/4akhilch-cmd/hangwatch/actions/workflows/ci.yml)
[![Live report](https://img.shields.io/badge/live%20report-GitHub%20Pages-2ea44f)](https://4akhilch-cmd.github.io/hangwatch/)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/4akhilch-cmd/hangwatch)
![QNX 8.0](https://img.shields.io/badge/QNX-SDP%208.0-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

On a real-time system the worst bugs don't crash. Two services `MsgSend()` to each other and wait forever. Two threads take the same two mutexes in opposite order. A high-priority job quietly starves a 10 ms control loop. The system looks alive; nothing moves.

Hangwatch has two halves:

- **`hangwatchd`**, a QNX resource manager that runs **on the target** (authoritative mode). Once a second it reads every thread's state through procfs (`devctl(DCMD_PROC_TIDSTATUS)`), reads the **owner of every contended pthread mutex from the blocked process's memory** and locates the mutex in `/proc/<pid>/pmap` so the host can **name it from the ELF symbols** (`stats_lock`, not `0x362c41c008`), builds the IPC and mutex wait-for graphs and finds cycles. A cycle that persists for 3 scans is a confirmed hang: logged to `slog2`, served as JSON at `/dev/hangwatch`, and (with `-t`) it starts `tracelogger` on the spot, so a kernel trace of the hung system is ready for the System Profiler.
- **`hangwatch`**, a host CLI. It watches a target over SSH, freezes a hash-manifested (SHA-256) incident bundle the moment a hang persists, explains it (rules + optional LLM, with the same report structure offline using templates and no network), runs a pre-flight check for 4 known QNX hang patterns (`hangwatch lint`; see [`docs/lint.md`](docs/lint.md) for its limits), and **verifies the fix** by comparing a capture of the fixed build against the incident: critical to clean, or the CI gate fails. Without `hangwatchd`, `pidin`-only mode works as a fallback (best-effort, no daemon): `pidin` reads threads one at a time, so a short wait can look like a cycle; daemon-confirmed owners win.

| | |
|---|---|
| QNX version | **QNX SDP 8.0** (QNX OS 8.0.0, free non-commercial licence via QNX Everywhere) |
| Target | **QEMU x86_64** built with `mkqnximage` (2 vCPUs, 1 GB, KVM); also **QEMU aarch64le** (`virt`, 2x Cortex-A57): both cycles confirmed, locks named from the ARM ELF, fix verified ([`docs/evidence/AARCH64.md`](docs/evidence/AARCH64.md)) |
| Toolchain | **`qcc` from SDP 8.0** (`-Vgcc_ntox86_64 -Werror`), `mkqnximage`, QNX Software Center 2.0.4 |
| Host tested | Windows 11 + **WSL2 Ubuntu 24.04** (QEMU 8.2.2, KVM); the Python CLI also runs on native Windows/macOS/Linux |
| Licence | MIT |

![Hangwatch report of a real QNX 8.0 incident](docs/img/report.png)

## For judges

| Criterion | Where to look |
|---|---|
| **Verify in 5 minutes** | **[`docs/JUDGES.md`](docs/JUDGES.md)** — 5 numbered checks (live replay, `qcc` + target transcript, raw `pidin` vs. Hangwatch lines, `devc-ser8250` hostage, 55/55 matrix) |
| Technological implementation | On-target resource manager [`hangwatchd.c`](target/hangwatchd/hangwatchd.c) (`resmgr_attach`, iofunc, dispatch); procfs scan with `DCMD_PROC_TIDSTATUS`, mutex owner read from `/proc/<pid>/as`, and `/proc/<pid>/pmap` mutex naming in [`hw_scan.c`](target/hangwatchd/hw_scan.c); orphaned-mutex `owner_alive` check in [`hw_json.c`](target/hangwatchd/hw_json.c); cycle detection in [`hw_graph.c`](target/hangwatchd/hw_graph.c); 5 failure demos, each with a fixed build, in [`target/src/`](target/src/); build & live target transcript (`qcc -Werror` x86_64 + aarch64le, `slog2`, `.kev` trace, recovery, `doctor`, `dashboard`) in [`docs/evidence/BUILD.md`](docs/evidence/BUILD.md) |
| Design | `watch` -> incident bundle -> `analyze` -> `verify` -> `check`, one CLI; [live report](https://4akhilch-cmd.github.io/hangwatch/) with the graph first; `python scripts/judge.py` runs every gate in one command |
| Potential impact | Works on any QNX 8.0 target over SSH (fallback best-effort `pidin`-only mode without the daemon); CI gate exit codes; hash-manifested (SHA-256) bundles for bug reports; MCP server for coding agents |
| Innovation & AI | Mutex owners re-read from the stuck process each scan and the lock named from ELF symbols (`pidin` shows a hex address and an owner, read one thread at a time); fixes verified on the target; AI incident report grounded in QNX 8.0 facts, with the same report structure offline (templates, no network); a 6-tool MCP server lets any coding agent run **diagnose -> locate the C line -> patch -> verify** on a real capture ([`docs/AGENT_DEMO.md`](docs/AGENT_DEMO.md), `python scripts/mcp_demo.py`) |
| Proof | **55 runs across 9 scenarios on a full running QNX 8.0 system, 55/55 pass, 0 unexpected critical/high findings** ([`docs/evidence/MATRIX.md`](docs/evidence/MATRIX.md)); real QNX 8.0 captures in [`samples/`](samples/) (bug and fixed for all 6 hang classes); codelab submitted to `qnx/codelabs` ([PR #163](https://github.com/qnx/codelabs/pull/163)) |
| Best Codelab / Tutorial | Hands-on lab (about an hour, 11 steps) in the official repo: [`qnx/codelabs` PR #163](https://github.com/qnx/codelabs/pull/163) ([`docs/codelab/`](docs/codelab/)): reproduce an IPC and an ABBA mutex deadlock with `pidin` and procfs, then fix and verify them |
| Best use of QNX-specific tech | Resource manager (`resmgr_attach`, iofunc), procfs `devctl(DCMD_PROC_TIDSTATUS)`, `/proc/<pid>/as` `sync_t` owner read, `/proc/<pid>/pmap`, `MsgSend`/`MsgReceive` wait-for edges, `_NTO_CHF_FIXED_PRIORITY`, `ThreadCtl(_NTO_TCTL_RUNMASK)`, `slog2f`, `tracelogger` `.kev`, `procmgr_ability`, `mkqnximage`, x86_64 + aarch64le |

Measured on our own demo programs on a 2-vCPU QNX 8.0 QEMU target (from `slog2` timestamps in [`samples/incident_bugs/slog2info.txt`](samples/incident_bugs/slog2info.txt), from the second `MsgSend()` for IPC or `mutex_demo running` + 200 ms for the second lock attempt to `hangwatchd`'s `HANG ... confirmed` line; best case on a 2-vCPU QEMU target, 1 s scans x 3 confirmations; not a field SLA): IPC **2.1 s and 2.4 s** (lines 7 -> 12, 51 -> 56) and mutex **2.9 s and 2.2 s** (lines 4 -> 9, 44 -> 50). Over 10 fresh runs ([`MATRIX.md`](docs/evidence/MATRIX.md)): IPC **2.2 / 2.5 / 3.0 s**, mutex **2.1 / 2.5 / 3.0 s** (min / median / max). Hangwatch measures only its own demo programs; no QNX performance evaluation is published.

**Full-system noise (`python scripts/system_noise.py`):** Every scan reads the whole running QNX 8.0 system — **22–29 processes, 118–132 threads** (`procnto-smp-instr`, `slogger2`, `io-sock`, `devb-eide`, `pipe`, `random`, `dumper`, `sshd`). Across all 55 matrix runs and 8 published captures: **0 false alarms across 118–132 threads per scan**. Hangwatch also catches a hang in a QNX system driver we did not write: stopping `devc-ser8250` with `SIGSTOP` flags `ksh` and `echo > /dev/ser1` as hostage clients ([`samples/incident_system_hostage`](samples/incident_system_hostage), [`docs/system_hostage.html`](docs/system_hostage.html)).

| Capture | Processes | Threads | Critical/High | System false alarms |
|---|---:|---:|---:|---:|
| `samples/incident_bugs` | 29 | 130 | 3 | 0 |
| `samples/incident_fixed` | 29 | 132 | 0 | 0 |
| `samples/incident_inversion` / `_fixed` | 22 / 22 | 118 / 119 | 1 / 0 | 0 |
| `samples/incident_orphan` / `_fixed` | 22 / 22 | 119 / 119 | 1 / 0 | 0 |
| `samples/incident_hostage` / `_fixed` | 23 / 23 | 120 / 121 | 1 / 0 | 0 |

## Why it matters on QNX

- **The failure mode in QNX markets is a stall, not a crash.** In a vehicle ECU, an infusion pump or a robot controller, a deadlocked service keeps its process alive and stops answering. A watchdog resets the board, the field log says "watchdog reset", and the evidence is gone. Hangwatch confirms the cycle on the target within seconds and freezes a hash-manifested bundle (and, with `-t`, a kernel trace) before anything resets.
- **On a microkernel a hang usually spans processes.** Drivers, file systems and the network stack are separate processes reached with `MsgSend()`, so a hang is often a cycle across several of them that no single-process debugger shows. `hangwatchd` builds the system-wide wait-for graph from procfs and follows `SEND`/`REPLY` and mutex edges across process boundaries. The serial-driver capture (`samples/incident_system_hostage`) shows the console shell stuck on QNX's own stopped `devc-ser8250`.
- **Real-time behaviour makes hangs deterministic, so they can be gated.** Fixed priorities, priority inheritance and synchronous message passing mean the same bug hangs the same way every run (55/55 in our matrix). That makes a release gate practical: `hangwatch verify` blocks the build until every critical/high finding of the incident is gone in the fixed build, and `hangwatch lint` flags the same patterns in C before the code runs.
- **Each hang class is one that real-time products actually ship with:**

  | Hang class | Where it bites in QNX markets | What Hangwatch gives the engineer |
  |---|---|---|
  | IPC deadlock (`MsgSend` cycle) | Two services that call each other, e.g. a sensor-fusion server and a diagnostics server, each waiting for the other's reply | Both processes, both `MsgSend` edges, frozen bundle |
  | Mutex deadlock (ABBA) | A config writer and a stats reporter in the same process taking two locks in opposite orders | The lock names (`stats_lock`, `cfg_lock`), owners, and the two source lines (`hangwatch lint`) |
  | Priority inversion | The classic real-time failure (the 1997 Mars Pathfinder resets were a priority inversion); on QNX it appears when a channel opts out of priority inheritance with `_NTO_CHF_FIXED_PRIORITY` | The high-priority client, the low-priority server and the middle-priority thread starving it |
  | Starvation | A FIFO job (compression, logging) on the CPU of a 10 ms control loop | The starved loop, the hog, its CPU share from `hogs` |
  | Orphaned mutex | An error path that returns while holding a lock; the waiter hangs forever with no cycle to find | The waiter, the lock name, and "owner tid N exited" |
  | Hostage server | A driver or service stopped by a debugger, a crash handler or `kill -STOP`; every client blocks | Every blocked client and the stopped server, including QNX's own `devc-ser8250` |

- **Who uses it:** QNX application and middleware teams in automotive, medical, industrial and robotics who debug "it froze once in the field" reports, and CI owners who want hang regressions to fail a build. Safety processes such as ISO 26262 and IEC 62304 expect evidence that a defect was fixed and verified; Hangwatch produces that kind of before/after evidence (it is not a certified tool).

## Cost to adopt

| What a team pays | Measured |
|---|---|
| CPU on the target | **0.2-0.4 % of one core** on QNX 8.0 x86_64 scanning ~127 threads every second (4-8 ms per 2 s `hogs` sample); 3-4 % on fully emulated aarch64le ([`docs/evidence/OVERHEAD.md`](docs/evidence/OVERHEAD.md)) |
| Memory and size | 2868 KB resident, a 29 KB binary (`qcc -O2`) |
| Integration | One line in the image buildfile, started from a startup script; no kernel patches, no instrumented kernel; unused abilities dropped with `procmgr_ability()` |
| CI | `hangwatch check` / `hangwatch verify` exit codes, SARIF 2.1.0, and a reusable GitHub Action ([`action.yml`](action.yml)) |

## What is new here

1. **One loop from source line to verified fix.** `hangwatch lint` flags the lock-order inversion at `mutex_demo.c:67`, `hangwatchd` confirms that same hang live on the target, and `hangwatch verify` shows it gone in the fixed build, all linked by source line in one report (`PREDICTED by lint at mutex_demo.c:67 -> CONFIRMED live by hangwatchd -> FIXED`).
2. **Lock names, not addresses.** The owner of a contended mutex is read from the blocked process's own memory (`sync_t.__owner` via `/proc/<pid>/as`), and the address is mapped through `/proc/<pid>/pmap` to an ELF symbol, so the report says `stats_lock` held by `stats_reporter` instead of `0x362c41c008`. The name is resolved per binary: `stats_lock` sits at `+0x2008` on x86_64 and `+0x2010` on aarch64le.
3. **Confirmed, not guessed.** `hangwatchd` reports a cycle only after 3 consecutive scans, and owners it confirmed override `pidin`'s one-thread-at-a-time reads; that took false alarms from 2 in our first matrix to 0 in 55 runs.
4. **Works for QNX's own services.** Stopping QNX's `devc-ser8250` driver is caught as a hostage server holding the shell, with no change to that driver.
5. **AI that works from measured state.** A 6-tool MCP server lets a coding agent analyze a capture, get the source line from `lint`, and run `verify` ([`docs/AGENT_DEMO.md`](docs/AGENT_DEMO.md)); `hangwatch explain` can add an LLM write-up grounded in the finding's evidence lines (Gemini, any OpenAI-compatible endpoint including a local model, or offline templates).

## Try it in 30 seconds

### No target (30 s)

```bash
git clone https://github.com/4akhilch-cmd/hangwatch && cd hangwatch && pip install .
hangwatch dashboard --replay samples/live_session
# -> Hangwatch dashboard (replay samples/live_session) listening at http://127.0.0.1:8765/
hangwatch verify samples/incident_bugs samples/incident_fixed
# -> PASS: all critical/high issues fixed and no new high+ regressions.
```

### With a QNX 8.0 target

Download `hangwatchd` (`x86_64` or `aarch64le`) from [Release v1.0.0](https://github.com/4akhilch-cmd/hangwatch/releases/tag/v1.0.0), copy it to the target (`scp hangwatchd-x86_64 root@<target>:/tmp/hangwatchd && ssh root@<target> /tmp/hangwatchd &`), then run:

```bash
hangwatch doctor --host 192.168.122.50                                 # checks SSH, pidin, /dev/hangwatch, slog2info, and hogs -> OK
hangwatch watch --host 192.168.122.50 --interval 1 --out incidents     # polls live and freezes a SHA-256 incident bundle on confirmed hangs
```

Offline judge check (runs all gates + 4 verify pairs with no QNX target): `python scripts/judge.py`.
More real-capture reports: [deadlocks + starvation](https://4akhilch-cmd.github.io/hangwatch/report.html) ([verify](https://4akhilch-cmd.github.io/hangwatch/verify.html)) · [priority inversion](https://4akhilch-cmd.github.io/hangwatch/inversion.html) ([verify](https://4akhilch-cmd.github.io/hangwatch/verify_inversion.html)) · [orphaned mutex](https://4akhilch-cmd.github.io/hangwatch/orphan.html) ([verify](https://4akhilch-cmd.github.io/hangwatch/verify_orphan.html)) · [hostage](https://4akhilch-cmd.github.io/hangwatch/hostage.html) ([verify](https://4akhilch-cmd.github.io/hangwatch/verify_hostage.html)) · [devc-ser8250 hostage](https://4akhilch-cmd.github.io/hangwatch/system_hostage.html) · or click **Open in Codespaces**.

## What a real incident looks like

Captured from QNX 8.0 in QEMU with `target/run_demo.sh bugs` ([`samples/incident_bugs`](samples/incident_bugs)):

| Finding | Severity | Evidence | Confirmed by |
|---|---|---|---|
| IPC deadlock `deadlock_demo` <-> `deadlock_demo` | critical | both `ipc_main` threads `SEND`-blocked on each other | `hangwatchd`: cycle seen in 12, 15, 17 consecutive scans (`hangwatch_1..3.json`) |
| Mutex deadlock `config_writer` <-> `stats_reporter` | critical | both `MUTEX`-blocked; owner of each mutex read from the process (the other thread) and each mutex **named from the ELF symbols**: `config_writer` waits for `stats_lock`, `stats_reporter` waits for `cfg_lock` | `hangwatchd`: seen in 15, 18, 20 consecutive scans |
| Starvation of `sensor_loop` (RR 10) by `telemetry_compress` (FIFO 60) | high | `sensor_loop` `READY` with no CPU progress across scans while the hog is `RUNNING`; deadline-miss lines in `slog2` | `hangwatchd` `ready_scans` + `pidin` |

**Priority inversion is real on QNX only when inheritance is switched off**, so we demonstrate exactly that ([`inversion_demo.c`](target/src/inversion_demo.c), [`samples/incident_inversion`](samples/incident_inversion)). The server channel is created with `_NTO_CHF_FIXED_PRIORITY`; in all 3 snapshots `brake_ctl` (FIFO 40) is `REPLY`-blocked, `actuator_srv` sits `READY` at **10**, and `infotainment` (FIFO 20) is `RUNNING`. With the fix (`ChannelCreate(0)`), the capture shows `actuator_srv` running at **40r**: it inherited its client's priority.

Then `target/run_demo.sh fixed` runs the corrected builds (same program names, from `/system/bin/fixed/`), and:

```
$ hangwatch verify samples/incident_bugs samples/incident_fixed
PASS: all critical/high issues fixed and no new high+ regressions.
FIXED  CRITICAL  deadlock        deadlock_demo
FIXED  CRITICAL  mutex_deadlock  mutex_demo
FIXED  HIGH      starvation      hog_demo
FIXED  MEDIUM    cpu_hog         hog_demo
...
```

![Before/after verification on QNX 8.0](docs/img/verify.png)

## What the QNX 8.0 target taught us

Each of these came from a capture that did not match our first assumption; each changed the code.

1. **The mutex owner is in the waiter's memory, not in procfs status.** `DCMD_PROC_TIDSTATUS` gives the blocked thread and the sync object's address. The owner is the low 16 bits of `sync_t.__owner` (the top bit means "someone is waiting"), read from `/proc/<pid>/as`. Verified on 8.0.0 only, so `hangwatchd` turns it off on other releases (`hw_version_guard`).
2. **`pidin` reads one thread at a time.** Two ordinary short waits can look like a mutex cycle. Our first matrix had 2 false alarms from this; daemon-confirmed owners now win over `pidin`'s (`trusted_owner`).
3. **Thread ids are reused.** A thread created after an owner exits can get the dead owner's tid, so only a thread that was already waiting when the owner died hangs forever. The orphan demo creates its waiter first for exactly this reason.
4. **A stopped driver is not "all threads STOPPED".** On `devc-ser8250` stopped with SIGSTOP, the receive thread shows `STOPPED` while the interrupt threads stay `INTR`. The hostage rule now asks "can any thread receive or run?" instead.
5. **Stopping a server from the shell that started it does not freeze it.** When the shell exits, the stopped process group is orphaned and gets SIGHUP + SIGCONT, which kills the server. The hostage capture stops it from a separate session.
6. **QNX prevents the textbook priority inversion by default.** A server receiving a message runs at the client's priority. The inversion only appears with `_NTO_CHF_FIXED_PRIORITY`, which is what the demo and the rule look for.
7. **A server with a thread in `RECEIVE` is not part of an IPC deadlock.** A `SEND` edge to a process that has a receiving thread is a momentary wait, not a cycle (`has_receiver()` in `hw_graph.c`, same check on the host).

## Commands

| Command | What it does |
|---|---|
| `hangwatch watch --host IP` | Polls the target every 2 s (`pidin` + `cat /dev/hangwatch`), shows a live table, and when a critical/high finding persists for 3 polls freezes `incidents/<UTC>-<rule>/` with all snapshots, logs, buildfiles, `findings.json`, `report.html` and a `MANIFEST.sha256`. |
| `hangwatch analyze DIR \| --host IP` | One-shot report: terminal and `--html`. Exit 2 on critical/high. |
| `hangwatch verify BEFORE AFTER` | Diffs findings by rule, program and thread: fixed / still present / new. Exit 0 only if every critical/high is fixed and nothing new at high+. |
| `hangwatch check DIR --fail-on high` | CI gate for a hardware-in-the-loop or QEMU test job. |
| `hangwatch collect --host IP --out DIR` | Save a capture for later or for a bug report. |
| `hangwatch mcp` | MCP server (stdio): `snapshot`, `analyze`, `explain`, `verify`, `lint`, `doctor`, so a coding agent can diagnose, locate, and verify fixes ([real agent transcript](docs/AGENT_DEMO.md), skill in [`skills/hangwatch`](skills/hangwatch/SKILL.md)). |

## What it detects

| Rule | Severity | How | Real sample |
|---|---|---|---|
| **IPC deadlock** (`deadlock`) | critical | Wait-for graph from `SEND`/`REPLY` threads and the pid they are blocked on (procfs `blocked.connect.pid`); every cycle. Ordinary client->server `REPLY` chains are not flagged. | [`samples/incident_bugs`](samples/incident_bugs) |
| **Mutex deadlock** (`mutex_deadlock`) | critical | Thread graph from `MUTEX`-blocked threads to the owner of the mutex (`sync_t.__owner` from `/proc/<pid>/as`, named via `/proc/<pid>/pmap` + ELF symbols; falls back to `pidin`). | [`samples/incident_bugs`](samples/incident_bugs) |
| **Orphaned mutex** (`orphaned_mutex`) | critical | A thread waits for a mutex whose owner thread **no longer exists** (`owner_alive` check in `hw_json.c` or `pidin` `pid-tid`); no cycle exists. Names the mutex from ELF symbols. | [`samples/incident_orphan`](samples/incident_orphan) |
| **Priority inversion** (`priority_inversion`) | high (critical if 3/3) | High-priority client `SEND`/`REPLY`/`MUTEX`-blocked on a lower-priority `READY` server while a medium-priority thread is `RUNNING` (e.g. `_NTO_CHF_FIXED_PRIORITY`). | [`samples/incident_inversion`](samples/incident_inversion) |
| **Hostage client** (`hostage`) | high (critical if 3/3) | A client thread is `SEND`- or `REPLY`-blocked on a server whose threads are all `STOPPED` (e.g. debugger or `kill -STOP`). | [`samples/incident_hostage`](samples/incident_hostage) |
| **Starvation** (`starvation`) | high | A thread stays `READY` with **no CPU progress** across scans (`hangwatchd` `sutime`) while a higher-priority thread is `RUNNING`; SMP-aware, confirmed with `slog2` deadline lines. | [`samples/incident_bugs`](samples/incident_bugs) |
| **Server saturation** (`server_saturation`) | high | Clients `SEND`-blocked on a server with no thread waiting in `MsgReceive`. | [`samples/incident_bugs`](samples/incident_bugs) |
| **Blame chain** | - | Every blocked thread is followed to its root blocker, shown on the graph. | [`samples/incident_bugs`](samples/incident_bugs) |
| **Buildfile boot race & missing libs** (`buildfile_boot_race`, `buildfile_missing_lib`) | medium / high | Detects servers launched in `.build` startup scripts without a matching `waitfor`, plus ELF `DT_NEEDED` libraries missing from the image buildfiles. | [`samples/demo_live`](samples/demo_live) |
| **CPU hog & log storms** (`cpu_hog`, `log_anomaly`) | medium / low | `hogs` CPU-equivalents above threshold; repeated error/deadline `slog2` patterns. | [`samples/incident_bugs`](samples/incident_bugs) |

Persistence matters: a finding seen once is marked *transient* and downgraded; one seen in 3/3 snapshots (or N daemon scans) is reported as is. Every finding carries evidence lines, an explanation and a concrete QNX 8.0 fix (Hangwatch does not depend on adaptive partitioning; it suggests priority changes, `SCHED_SPORADIC`, runmasks, lock order, `MsgReceive` worker threads, `_NTO_TIMEOUT_SEND/REPLY`).

**AI incident report.** With `GEMINI_API_KEY` (or `HANGWATCH_LLM=openai` + `OPENAI_BASE_URL`/`OPENAI_API_KEY`), the model gets all findings, blame chains and persistence plus QNX 8.0 facts, and writes: a summary for a manager, the single root cause, an ordered fix plan with exact API lines, and what to capture next. `--offline` produces the same report structure offline (templates, no network), so the report is never empty.

## Complementary: when to use System Profiler vs. Hangwatch

| | Momentics System Profiler (kernel trace) | Hangwatch |
|---|---|---|
| Best for | Microsecond kernel event timelines, interrupt/scheduling analysis, and deep post-capture tracing | Always-on persistent hang detection (`hangwatchd`), lock owners & ELF symbol names, and automated CI gates (`check`, `verify`) |
| Workflow | Instrumented kernel + `tracelogger` + Momentics GUI | Daemon + SSH CLI, single-file HTML report, and automatic `tracelogger` trigger (`-t`) on confirmed hangs |
| Resolution | Microseconds, every kernel event | Scan interval (1 s on target, 2 s from host), persistent thread states and lock owners |

They work together: Hangwatch detects that a hang persisted, names the blocked threads and mutex, and starts `tracelogger` so you can open the captured `.kev` trace directly in Momentics System Profiler. Hangwatch measures only its own demo programs; no QNX performance evaluation is published.

## Architecture

```mermaid
flowchart LR
    subgraph T["QNX 8.0 target (QEMU x86_64)"]
        HWD["hangwatchd (resource manager)<br/>procfs DCMD_PROC_TIDSTATUS<br/>mutex owner from /proc/pid/as<br/>IPC + mutex cycle detection"]
        DEV["/dev/hangwatch (JSON)"]
        SLOG["slog2: HANG ... confirmed"]
        APPS["your services<br/>(demos: MsgSend cycle, ABBA mutex, FIFO hog)"]
        PIDIN["pidin · hogs · slog2info"]
        APPS -.-> HWD
        HWD --> DEV
        HWD --> SLOG
    end
    subgraph H["Host: hangwatch (Python)"]
        W["watch / collect<br/>SSH (paramiko)"]
        P["parsers + merge<br/>daemon rows over pidin"]
        R["rules + blame chain<br/>persistence"]
        X["explain<br/>LLM or offline"]
        O["incident bundle + SHA-256<br/>HTML · JSON · terminal"]
        V["verify / check<br/>before vs after, CI gate"]
        M["MCP server"]
    end
    DEV -- SSH --> W
    PIDIN -- SSH --> W
    W --> P --> R --> X --> O
    R --> V
    R --> M
```

## Run it on QNX 8.0 (QEMU)

Tested on Windows 11 + WSL2 Ubuntu 24.04; a native Ubuntu host works the same way.

1. **Get QNX SDP 8.0.** Create a myQNX account, request the free non-commercial licence at <https://www.qnx.com/products/everywhere/>, and deploy it to yourself in the myQNX License Manager.
2. **Host packages** (Ubuntu): `sudo apt install qemu-system-x86 qemu-utils bridge-utils net-tools libvirt-daemon-system libvirt-clients build-essential python3-venv` (`libvirt` provides the `virbr0` bridge that `mkqnximage` uses).
3. **Install SDP 8.0** into `~/qnx800` with the QNX Software Center (`qnxsoftwarecenter_clt ... -syncLicenseKeys`, `-activateAll`, then `-mirrorBaseline qnx800 -installBaseline com.qnx.qnx800 -destination ~/qnx800`).
4. **Create the QEMU image once:**
   ```bash
   source ~/qnx800/qnxsdp-env.sh
   ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519
   mkdir -p ~/qnxvm && cd ~/qnxvm
   mkqnximage --type=qemu --arch=x86_64 --ssh-ident=$HOME/.ssh/id_ed25519.pub --hostname=hangwatch --cpu=2 --ram=1G
   ```
5. **Build with `qcc` and boot** (static IP 192.168.122.50):
   ```bash
   ./target/rebuild_vm.sh     # target/build.sh (qcc: hangwatchd + 5 demos x {bug, fixed}), mkqnximage --build --run=-h
   ```
6. **Watch the hang happen, then verify the fix:**
   ```bash
   hangwatch watch --host 192.168.122.50 &                  # live view, freezes incidents/<UTC>-deadlock/
   ssh root@192.168.122.50 /system/bin/lens_demo.sh bugs    # start the three bugs (+ hangwatchd)
   ./target/run_demo.sh bugs  my_bugs                       # capture 3 snapshots + daemon JSON
   ./target/run_demo.sh fixed my_fixed                      # same programs, fixed builds
   hangwatch verify samples/my_bugs samples/my_fixed
   ```
   On the target itself: `cat /dev/hangwatch` and `slog2info -b hangwatchd`.

## Where to find the QNX connection

| What | File |
|---|---|
| **On-target resource manager**: `resmgr_attach("/dev/hangwatch")`, `iofunc` read handler, `dispatch_*` loop, scanner thread, `slog2` alerts | [`target/hangwatchd/hangwatchd.c`](target/hangwatchd/hangwatchd.c) |
| **procfs scan**: `devctl(DCMD_PROC_TIDSTATUS)` over `/proc/<pid>/ctl`, thread names via `DCMD_PROC_THREADCTL(_NTO_TCTL_NAME)`, mutex owner (`sync_t.__owner`) read from `/proc/<pid>/as` | [`target/hangwatchd/hw_scan.c`](target/hangwatchd/hw_scan.c) |
| IPC + mutex wait-for graph and cycle persistence | [`target/hangwatchd/hw_graph.c`](target/hangwatchd/hw_graph.c) |
| Message-passing deadlock demo + fix (`ChannelCreate`, `ConnectAttach`, `MsgSend`/`MsgReceive`, server thread) | [`target/src/deadlock_demo.c`](target/src/deadlock_demo.c) |
| ABBA mutex deadlock demo + fix (lock order) | [`target/src/mutex_demo.c`](target/src/mutex_demo.c) |
| Starvation demo + fix (`SCHED_FIFO`/`SCHED_RR`, `ThreadCtl(_NTO_TCTL_RUNMASK)`) | [`target/src/hog_demo.c`](target/src/hog_demo.c) |
| Priority inversion through message passing + fix (`_NTO_CHF_FIXED_PRIORITY` vs default inheritance) | [`target/src/inversion_demo.c`](target/src/inversion_demo.c) |
| Orphaned mutex demo + fix (loader exits holding `calib_lock` vs unlocking before exit) | [`target/src/orphan_demo.c`](target/src/orphan_demo.c) |
| Buildfile adding everything to the image (fixed builds under `/system/bin/fixed/`) | [`target/hangwatch_demo.build`](target/hangwatch_demo.build) |
| `qcc` build, `mkqnximage` boot, on-target demo script, capture script | [`target/build.sh`](target/build.sh), [`target/rebuild_vm.sh`](target/rebuild_vm.sh), [`target/lens_demo.sh`](target/lens_demo.sh), [`target/run_demo.sh`](target/run_demo.sh) |
| Host parsers for `pidin`, `hogs`, `slog2info`, `pidin info`, buildfiles, ELF, daemon JSON | [`hangwatch/parsers/`](hangwatch/parsers/) |
| Real QNX 8.0 captures (incident, fixed, older single-snapshot ones) and the qcc-built ELF binaries | [`samples/`](samples/) |

## Project layout

```
target/      QNX 8.0 side: hangwatchd (C resource manager), demos + fixed builds, buildfile, qcc/mkqnximage scripts
hangwatch/   host CLI: collect/watch, parsers, rules, explain, reports, verify, MCP server
samples/     real captures from the QEMU target
tests/       pytest suite, runs offline against the real captures
skills/      agent skill for coding agents on a QNX dev desktop
docs/        live report (GitHub Pages), Devpost text, video script, screenshots
scripts/     judge.py (one-command check), sanitize_samples.py
```

## Quality

`python scripts/judge.py` runs `ruff`, `ruff format --check`, `mypy --strict`, `pytest` (95 tests; Python engine coverage ~95%, gate 90%; the C daemon is tested on the target by the matrix), link checks, claim consistency checks, `hangwatch lint` bug-vs-fixed checks, and all 4 real-capture verify pairs. The C side builds with `-Wall -Wextra -Werror`. CI runs on Ubuntu (Python 3.11, 3.12) and Windows.

**Published data.** Hangwatch measures only its own demo programs; no QNX performance evaluation is published. [`scripts/sanitize_samples.py`](scripts/sanitize_samples.py) keeps only our own programs' rows in `hogs` and our own `slog2` buffers in the published samples.

## Safety & Limitations

> **For development and test targets; do not deploy on production targets as is.** `hangwatchd` reads `/proc/<pid>/ctl`, `/proc/<pid>/as` (`O_RDONLY`), and `/proc/<pid>/pmap` as `root`, never modifies target processes, guards the empirical QNX 8.0.0 `sync_t.__owner & 0xffff` read behind `uname()` (`hw_version_guard()`), and locks away unused root abilities via `procmgr_ability()` (`hw_drop_abilities()`). `/dev/hangwatch` is unauthenticated (`0444`). Full details and blind spots (condvars/semaphores, tid reuse, `pidin`-only races, optional `-x` recovery hook): [`docs/SAFETY.md`](docs/SAFETY.md).

## Limits and next steps

- Snapshot-based: detection time is bounded by the scan interval (1 s on target, 2 s from the host). Sub-millisecond timing problems need a kernel trace (`tracelogger` + System Profiler); Hangwatch starts `tracelogger` when a hang confirms so both tools complement each other.
- Condvar waits and `pthread_join` chains are shown but not yet turned into cycle findings.
- Next: run `hangwatchd` under a `secpol` security policy with only the procfs abilities it needs, and run the `aarch64le` build on physical Raspberry Pi 4/5 hardware (it already runs on QNX 8.0 aarch64le in QEMU: [`docs/evidence/AARCH64.md`](docs/evidence/AARCH64.md)).

## Codelab

[Find deadlocks on QNX 8.0 with pidin and procfs](docs/codelab/debug-hung-qnx-procfs.md), submitted to `qnx/codelabs` ([PR #163](https://github.com/qnx/codelabs/pull/163)): build both hangs, read them with `pidin`, and write the procfs scanner behind `hangwatchd` in about 80 lines.

## Licence

MIT, see [LICENSE](LICENSE).
