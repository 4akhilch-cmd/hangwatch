"""Thread starvation detection for READY threads preempted by higher-priority hogs."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from hangwatch.model import Finding, ProcessCpu, RuleConfig, Snapshot, Thread

_DEADLINE_RE = re.compile(r"deadline|overrun|late|miss", re.IGNORECASE)
_MAX_LOG_EVIDENCE = 3


def _corroborating_logs_by_pid(snapshot: Snapshot) -> dict[int, list[str]]:
    """Index slog2 lines mentioning deadline/overrun/late/miss by PID."""
    by_pid: dict[int, list[str]] = defaultdict(list)
    for event in snapshot.logs:
        if event.pid is not None and _DEADLINE_RE.search(event.message):
            by_pid[event.pid].append(event.raw_line)
    return dict(by_pid)


def _find_hog_threads(
    snapshot: Snapshot,
    hog_procs: dict[int, ProcessCpu],
) -> list[Thread]:
    """Return RUNNING threads belonging to CPU-hog processes, highest priority first."""
    running = [
        thread
        for thread in snapshot.threads
        if thread.state == "RUNNING" and thread.pid in hog_procs
    ]
    return sorted(running, key=lambda t: t.prio, reverse=True)


def _is_idle_thread(thread: Thread) -> bool:
    """Return True if ``thread`` is a kernel idle thread."""
    return thread.prio == 0 or thread.thread_name.startswith("idle_cpu")


def _select_starving_hog(victim: Thread, hogs: list[Thread]) -> Thread | None:
    """Pick the highest-priority hog thread that can preempt ``victim``."""
    same_pid_hogs = [h for h in hogs if h.pid == victim.pid and h.prio > victim.prio]
    if same_pid_hogs:
        return same_pid_hogs[0]
    higher = [h for h in hogs if h.prio > victim.prio]
    return higher[0] if higher else None


def _make_starvation_finding(
    victim: Thread,
    hog: Thread,
    hog_cpu: ProcessCpu,
    victim_logs: list[str],
) -> Finding:
    """Construct a starvation :class:`Finding` with evidence and remediation."""
    victim_label = victim.thread_name or Path(victim.process_name).name or victim.process_name
    hog_label = hog.thread_name or Path(hog.process_name).name or hog.process_name
    evidence = [victim.raw_line, hog.raw_line, *victim_logs[:_MAX_LOG_EVIDENCE]]
    root_label = (
        f"{Path(hog.process_name).name or hog.process_name}:{hog_label}({hog.pid}:{hog.tid})"
    )
    return Finding(
        rule_id="starvation",
        severity="high",
        title=(
            f"Thread starvation: {victim_label} (prio {victim.prio}{victim.policy}) "
            f"starved by {hog_label} (prio {hog.prio}{hog.policy})"
        ),
        evidence=evidence,
        explanation=(
            f"Thread '{victim_label}' (pid {victim.pid}, tid {victim.tid}) is READY at "
            f"priority {victim.prio}{victim.policy} while '{hog_label}' (pid {hog.pid}, "
            f"tid {hog.tid}) is RUNNING at higher priority {hog.prio}{hog.policy} "
            f"consuming {hog_cpu.cpu_equiv:.2f} CPUs; root blocker: {root_label}."
        ),
        fix=(
            "Lower the hog thread's priority below the control loop, switch it from "
            "SCHED_FIFO to SCHED_SPORADIC (sched_ss_low_priority, sched_ss_repl_period, "
            "sched_ss_init_budget), move it to another CPU via "
            "ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET_INHERIT), or add a yield/sleep in "
            "the busy loop."
        ),
        pids=sorted({victim.pid, hog.pid}),
        root_blocker=root_label,
    )


def check_starvation(snapshot: Snapshot, config: RuleConfig) -> list[Finding]:
    """Detect READY lower-priority threads starved by a RUNNING higher-priority CPU hog."""
    hog_procs = {
        proc.pid: proc
        for proc in snapshot.cpu
        if not proc.is_idle and proc.cpu_equiv >= config.cpu_threshold
    }
    hog_threads = _find_hog_threads(snapshot, hog_procs)
    if not hog_threads:
        return []

    logs_by_pid = _corroborating_logs_by_pid(snapshot)
    saturated_cpus = sum(proc.cpu_equiv for proc in hog_procs.values())
    all_cpus_busy = saturated_cpus >= snapshot.ncpus * config.cpu_threshold
    findings: list[Finding] = []

    for victim in snapshot.threads:
        if victim.state != "READY" or _is_idle_thread(victim):
            continue
        if snapshot.has_daemon and victim.ready_scans == 0:
            continue  # hangwatchd saw it make CPU progress: preempted, not starved
        hog = _select_starving_hog(victim, hog_threads)
        if hog is None:
            continue
        victim_logs = logs_by_pid.get(victim.pid, [])
        if not (all_cpus_busy or victim.pid == hog.pid or victim_logs):
            continue
        findings.append(_make_starvation_finding(victim, hog, hog_procs[hog.pid], victim_logs))
    return findings
