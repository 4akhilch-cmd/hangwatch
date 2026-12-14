---
name: hangwatch
description: Diagnose QNX Neutrino 8.0 IPC deadlocks, mutex cycles, thread starvation, CPU hogs, server saturation, and buildfile library issues locally or live over SSH.
---

# Hangwatch — QNX Neutrino 8.0 Hang & Starvation Analyzer

Use this skill whenever investigating a hung, deadlocked, or slow QNX 8.0 target, validating a QNX IFS/system buildfile against compiled ELF binaries, or verifying that a real-time scheduling or IPC fix resolved an incident.

## Core Commands

- **Analyze a captured snapshot folder**:
  ```bash
  hangwatch analyze samples/demo_live --binary samples/demo_live/bin/hog_demo --html reports/demo.html --offline
  ```
  Pass `--all` to include low-severity slog2 notes and logs from exited PIDs.
- **Analyze a live QNX target over SSH**:
  ```bash
  hangwatch analyze --host 192.168.122.50 --user root --html reports/live.html
  ```
- **Watch a live target and freeze a SHA-256 incident bundle on persistent hangs**:
  ```bash
  hangwatch watch --host 192.168.122.50 --interval 2 --out incidents/
  ```
- **Verify a fix (before vs. after)**:
  ```bash
  hangwatch verify samples/demo_live samples/healthy --html reports/verify.html
  ```
  Exits `0` only when every critical/high issue from BEFORE is fixed and zero new high+ regressions appear.
- **CI severity gate**:
  ```bash
  hangwatch check samples/demo_live --fail-on high
  ```
- **Run as an MCP server (stdio JSON-RPC 2.0)**:
  ```bash
  hangwatch mcp
  ```
  Exposes `snapshot`, `analyze`, `explain`, and `verify`.

## Reading Findings

- **Severity**: `critical` (IPC/mutex deadlock), `high` (thread starvation, server saturation, missing DT_NEEDED library or non-executable `bin/` perms), `medium` (CPU hog >= 0.8 CPUs, repeated error/deadline logs), `low` (hidden by default; use `--all`).
- **Persistence**: Multi-snapshot folders (`pidin_1.txt..pidin_N.txt` or `hangwatch_1.json..N`) annotate persistence (e.g. `3/3 snapshots over 4 s`) and downgrade single-frame spikes as `transient`.
- **Root blocker**: Blame chains follow `SEND`/`REPLY`/`MUTEX` wait edges to identify the root blocker thread/process.
- **QNX 8.0 notes**: Adaptive Partitioning is discontinued in QNX 8.0 — prefer lowering hog priorities, `SCHED_SPORADIC`, CPU affinity via `ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET_INHERIT)`, or periodic yield/sleep.
