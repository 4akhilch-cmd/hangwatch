# QNX Lens

**Point it at a QNX 8.0 target and it tells you, in plain English, which threads are deadlocked or starved, who is hogging the CPU, and the exact fix.**

QNX Lens is a host-side diagnostics tool for QNX 8.0 developers. It collects `pidin`, `hogs`, `slog2info` and your image buildfiles from a running target over SSH (or reads saved captures), parses them, runs QNX-aware rule checks, and produces a terminal report and a single-file HTML dashboard. An optional LLM writes a root-cause summary; without an API key it still gives a complete report.

| | |
|---|---|
| QNX version | **QNX SDP 8.0** (QNX OS 8.0.0, non-commercial licence via QNX Everywhere) |
| Target | **QEMU x86_64** virtual machine built with `mkqnximage` (2 vCPUs, 1 GB, KVM) |
| Toolchain | **`qcc` from SDP 8.0** (`-Vgcc_ntox86_64`), `mkqnximage`, QNX Software Center 2.0.4 |
| Host OS tested | Windows 11 + **WSL2 Ubuntu 24.04** (QEMU 8.2.2, KVM); the Python tool also runs on native Windows |
| Licence | MIT |

![QNX Lens HTML report](docs/img/report.png)

## Why

On a real-time system the scariest bugs are not crashes. They are threads that silently stop making progress: two services that `MsgSend()` to each other and wait forever, or a high-priority thread that starves a control loop so it misses every deadline. QNX already exposes everything you need to see this (`pidin` states and blocked-on pids, `hogs`, `slog2`), but reading it under pressure takes expertise. QNX Lens does that reading for you, in seconds, and shows the evidence.

**First responder, not a trace lab.** Kernel-trace tools (tracelogger + Momentics System Profiler) give the deepest view, but they need an instrumented kernel, a capture plan and an expert. QNX Lens needs only what every QNX 8.0 image already has (`pidin`, `hogs`, `slog2info`) plus SSH, so it works on a test rig or a field unit in the first minute of an incident, and tells you whether a trace is even needed.

## What it detects

| Rule | Severity | How |
|---|---|---|
| **Message-passing deadlock** | critical | Builds a wait-for graph from threads in `SEND`/`REPLY` state and the pid they are blocked on; reports every cycle. Ordinary clientâ†’server `REPLY` chains are not flagged. |
| **Priority starvation** | high | A thread sits `READY` at priority *p* while a higher-priority thread of a process using about a full CPU is `RUNNING`; confirmed with deadline/overrun lines from `slog2`. |
| **CPU hog** | medium | `hogs` usage converted to CPU-equivalents (uses the CPU count from `pidin info`). |
| **Log storms and errors** | low/medium | Repeated `slog2` messages (numbers normalised) and error-like messages. |
| **Buildfile gaps** | high | Reads `DT_NEEDED` from your QNX ELF binaries and checks every library is in the image buildfiles; checks permissions on `bin/` entries. |

Every finding comes with the evidence lines, a plain-English explanation and a concrete fix (QNX API, scheduling change, or buildfile line).

## Architecture

```mermaid
flowchart LR
    subgraph T["QNX 8.0 target (QEMU x86_64)"]
        D1["deadlock_demo a/b<br/>MsgSend cycle"]
        D2["hog_demo<br/>FIFO 60 vs RR 10"]
        CMD["pidin Â· hogs Â· slog2info Â· pidin info"]
    end
    subgraph H["Host: QNX Lens (Python)"]
        C["collect.py<br/>SSH (paramiko) or folder"]
        P["parsers<br/>pidin Â· hogs Â· slog2 Â· buildfile Â· ELF"]
        R["rules<br/>deadlock Â· starvation Â· cpu Â· logs Â· buildfile"]
        E["explain.py<br/>LLM or offline"]
        O["reports<br/>terminal Â· HTML Â· JSON"]
    end
    B["*.build files +<br/>qcc binaries"]
    CMD -- SSH --> C
    B --> P
    C --> P --> R --> E --> O
```

## Quick start (no QNX needed)

The repo ships real captures from a QNX 8.0 QEMU target, so you can try it in a minute:

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
qnx-lens analyze samples/demo_live \
    --binary samples/demo_live/bin/hog_demo --binary samples/demo_live/bin/deadlock_demo \
    --html reports/demo.html --offline
qnx-lens analyze samples/healthy --offline               # baseline: no critical/high findings
```

For an AI explanation, `pip install -e .[ai]`, set `GEMINI_API_KEY` (or `QNX_LENS_LLM=openai` with `OPENAI_BASE_URL`/`OPENAI_API_KEY`) and drop `--offline`.

## Full build and run on QNX 8.0 (QEMU)

Tested on Windows 11 + WSL2 Ubuntu 24.04. A native Ubuntu host works the same way.

1. **Get QNX SDP 8.0.** Create a myQNX account, request the free non-commercial licence at <https://www.qnx.com/products/everywhere/>, accept and deploy it to yourself in the myQNX License Manager.
2. **Install host packages** (Ubuntu):
   ```bash
   sudo apt install qemu-system-x86 qemu-utils bridge-utils net-tools libvirt-daemon-system libvirt-clients build-essential python3-venv
   ```
   `libvirt` provides the `virbr0` bridge with DHCP that `mkqnximage` uses for QEMU networking.
3. **Install SDP 8.0** with the QNX Software Center (Linux host installer `qnx-setup-2.0.4-â€¦-linux.run`), into `~/qnx800`. Command-line form:
   ```bash
   qnxsoftwarecenter_clt -myqnx.user <email> -myqnx.password <pw> -syncLicenseKeys
   qnxsoftwarecenter_clt -myqnx.user <email> -myqnx.password <pw> -activateAll
   qnxsoftwarecenter_clt -myqnx.user <email> -myqnx.password <pw> \
       -mirrorBaseline qnx800 -installBaseline com.qnx.qnx800 -destination ~/qnx800
   ```
4. **Create the QEMU image once** (with an SSH key so the tool can log in):
   ```bash
   source ~/qnx800/qnxsdp-env.sh
   ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519
   mkdir -p ~/qnxvm && cd ~/qnxvm
   mkqnximage --type=qemu --arch=x86_64 --ssh-ident=$HOME/.ssh/id_ed25519.pub --hostname=qnxlens --cpu=2 --ram=1G
   ```
5. **Build the demos with `qcc`, add them to the image and boot it** (static IP 192.168.122.50):
   ```bash
   ./target/rebuild_vm.sh          # runs target/build.sh, mkqnximage --build --run=-h, waits for SSH
   ```
6. **Trigger the bugs and analyze the live target:**
   ```bash
   ./target/run_demo.sh bugs live_now               # starts both bugs, captures into samples/live_now
   qnx-lens analyze --host 192.168.122.50 --html reports/live.html
   ```

## Where to find the QNX connection

| What | File |
|---|---|
| Deadlock demo: `ChannelCreate`, `ConnectAttach`, `MsgSend`/`MsgReceive`, `slog2` | [`target/src/deadlock_demo.c`](target/src/deadlock_demo.c) |
| Starvation demo: `SCHED_FIFO`/`SCHED_RR` priorities, `ThreadCtl(_NTO_TCTL_RUNMASK)`, `slog2` | [`target/src/hog_demo.c`](target/src/hog_demo.c) |
| Buildfile adding the demos to the QNX image | [`target/qnxlens_demo.build`](target/qnxlens_demo.build) |
| `qcc` build script (`-Vgcc_ntox86_64`, `-lslog2`) | [`target/build.sh`](target/build.sh) |
| QEMU image build/boot with `mkqnximage` | [`target/rebuild_vm.sh`](target/rebuild_vm.sh) |
| Script run on the target to start the bugs | [`target/lens_bugs.sh`](target/lens_bugs.sh) |
| Capture of `pidin` / `hogs` / `slog2info` / `pidin info` over SSH | [`target/run_demo.sh`](target/run_demo.sh), [`qnx_lens/collect.py`](qnx_lens/collect.py) |
| Parsers for QNX output | [`qnx_lens/parsers/pidin.py`](qnx_lens/parsers/pidin.py), [`hogs.py`](qnx_lens/parsers/hogs.py), [`slog2.py`](qnx_lens/parsers/slog2.py), [`info.py`](qnx_lens/parsers/info.py), [`buildfile.py`](qnx_lens/parsers/buildfile.py), [`elf.py`](qnx_lens/parsers/elf.py) |
| QNX-aware rules (SEND/REPLY wait-for graph, priority starvation) | [`qnx_lens/rules/`](qnx_lens/rules/) |
| Real captures from QNX 8.0 in QEMU (healthy and with bugs), image buildfiles, demo ELF binaries | [`samples/`](samples/) |

## Project layout

```
target/     QNX 8.0 side: C demos, buildfile snippet, qcc + mkqnximage scripts
samples/    real captures from the QEMU target (healthy/ and demo_live/)
qnx_lens/   host tool: parsers, rules, explain, reports, CLI
tests/      pytest suite (runs offline against the real captures)
docs/       Devpost text, video script, screenshots
```

## Tests

```bash
pip install -e .[dev]
ruff check . && mypy --strict qnx_lens && pytest --cov=qnx_lens
```
CI runs the same gates on every push (GitHub Actions).

## Limits and next steps

- `pidin` is a snapshot: a long `SEND` block is visible, its duration is not. Next: sample several snapshots and report how long each block lasted.
- Mutex deadlocks (`MUTEX` state, owner from `pidin` mutex info) and condvar waits are the next rules.
- Planned: tracelogger (`kev`) import for exact timelines, and a `SCHED_SPORADIC` budget suggestion for starved control loops (APS is discontinued in QNX 8.0).

## Licence

MIT, see [LICENSE](LICENSE).
