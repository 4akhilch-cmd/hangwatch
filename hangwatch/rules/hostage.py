"""Hostage client detection: thread SEND/REPLY-blocked on a fully STOPPED server."""

from __future__ import annotations

from collections import defaultdict

from hangwatch.model import Finding, Snapshot, Thread


def _make_hostage_finding(
    snapshot: Snapshot, thread: Thread, server_pid: int, server_threads: list[Thread]
) -> Finding:
    """Build a hostage-client Finding with QNX 8.0 remediation advice."""
    client_name = snapshot.process_basename_for_pid(thread.pid)
    server_name = snapshot.process_basename_for_pid(server_pid)
    return Finding(
        rule_id="hostage",
        severity="high",
        title=(
            f"Hostage client: {client_name} (PID {thread.pid}) "
            f"{thread.state}-blocked on stopped server {server_name} (PID {server_pid})"
        ),
        evidence=[thread.raw_line, *[t.raw_line for t in server_threads]],
        explanation=(
            f"{client_name} (PID {thread.pid}:{thread.tid}) is {thread.state}-blocked on "
            f"{server_name} (PID {server_pid}), which is stopped (no thread can receive), "
            f"leaving the client held hostage indefinitely."
        ),
        fix=(
            "The server was stopped (debugger or kill -STOP) while holding a client. "
            "Enable _NTO_CHF_UNBLOCK on the server channel and use TimerTimeout() on the "
            "client, or configure HAM/SLM to detect and restart a stopped server."
        ),
        pids=sorted({thread.pid, server_pid}),
        root_blocker=f"stopped server {server_name} (PID {server_pid})",
    )


_SERVING_STATES = frozenset({"RECEIVE", "RUNNING", "READY"})


def _cannot_serve(threads: list[Thread]) -> bool:
    """A stopped server: some thread STOPPED and none able to receive or run.

    On QNX 8.0 a SIGSTOPped driver's receive thread shows STOPPED while its
    interrupt threads stay INTR (seen on devc-ser8250), so "all STOPPED" misses it.
    """
    states = {t.state for t in threads}
    return "STOPPED" in states and not states & _SERVING_STATES


def check_hostage(snapshot: Snapshot) -> list[Finding]:
    """Detect threads SEND- or REPLY-blocked on a stopped process that cannot receive."""
    by_pid: dict[int, list[Thread]] = defaultdict(list)
    for thread in snapshot.threads:
        by_pid[thread.pid].append(thread)

    stopped_pids = {pid for pid, tlist in by_pid.items() if _cannot_serve(tlist)}
    if not stopped_pids:
        return []

    findings: list[Finding] = []
    seen_pairs: set[tuple[int, int]] = set()
    for thread in snapshot.threads:
        server_pid = thread.blocked_int
        if (
            thread.state not in {"SEND", "REPLY"}
            or server_pid is None
            or server_pid == thread.pid
            or server_pid not in stopped_pids
        ):
            continue
        pair = (thread.pid, server_pid)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        findings.append(_make_hostage_finding(snapshot, thread, server_pid, by_pid[server_pid]))
    return findings
