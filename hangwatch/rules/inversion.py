"""Priority-inversion detection for QNX message passing and pthread mutexes."""

from __future__ import annotations

from pathlib import Path

from hangwatch.model import Finding, Snapshot, Thread


def _label(thread: Thread) -> str:
    """Return thread name or process basename."""
    return thread.thread_name or Path(thread.process_name).name or f"pid:{thread.pid}"


def _find_low_owner(thread: Thread, threads: list[Thread]) -> Thread | None:
    """Find a READY server/mutex-owner thread running at lower priority than ``thread``."""
    if thread.state == "MUTEX" and thread.mutex_owner_tid is not None:
        owner_pid = thread.blocked_int or thread.pid
        return next(
            (
                cand
                for cand in threads
                if cand.pid == owner_pid
                and cand.tid == thread.mutex_owner_tid
                and cand.state == "READY"
                and 0 < cand.prio < thread.prio
            ),
            None,
        )
    if thread.state in {"SEND", "REPLY"} and thread.blocked_int is not None:
        target_pid = thread.blocked_int
        return next(
            (
                cand
                for cand in threads
                if cand.pid == target_pid
                and not (cand.pid == thread.pid and cand.tid == thread.tid)
                and cand.state == "READY"
                and 0 < cand.prio < thread.prio
            ),
            None,
        )
    return None


def _make_inversion_finding(client: Thread, server: Thread, preemptor: Thread) -> Finding:
    """Construct a priority-inversion :class:`Finding` with exact title and QNX 8.0 fix."""
    c_lbl, s_lbl, m_lbl = _label(client), _label(server), _label(preemptor)
    m_proc = Path(preemptor.process_name).name or preemptor.process_name
    root = f"{m_proc}:{m_lbl}({preemptor.pid}:{preemptor.tid})"
    return Finding(
        rule_id="priority_inversion",
        severity="high",
        title=(
            f"Priority inversion: {c_lbl} ({client.prio}{client.policy}) waits for "
            f"{s_lbl} ({server.prio}{server.policy}), preempted by "
            f"{m_lbl} ({preemptor.prio}{preemptor.policy})"
        ),
        evidence=[client.raw_line, server.raw_line, preemptor.raw_line],
        explanation=(
            "QNX passes the client's priority to the server by default; a server stuck "
            "below its client means the channel was created with _NTO_CHF_FIXED_PRIORITY "
            f"(or a mutex with PTHREAD_PRIO_NONE); root blocker: {root}."
        ),
        fix=(
            "Create the channel without _NTO_CHF_FIXED_PRIORITY (ChannelCreate(0)), "
            "or set the mutex protocol to PTHREAD_PRIO_INHERIT."
        ),
        pids=sorted({client.pid, server.pid, preemptor.pid}),
        root_blocker=root,
    )


def check_priority_inversion(snapshot: Snapshot) -> list[Finding]:
    """Detect high-priority threads blocked on lower-priority READY servers/mutex owners."""
    running = [t for t in snapshot.threads if t.state == "RUNNING"]
    if not running:
        return []
    findings: list[Finding] = []
    seen_pairs: set[tuple[int, int, int, int]] = set()
    for client in snapshot.threads:
        if client.state not in {"SEND", "REPLY", "MUTEX"}:
            continue
        server = _find_low_owner(client, snapshot.threads)
        if server is None:
            continue
        preemptor = next(
            (m for m in running if server.prio < m.prio < client.prio),
            None,
        )
        if preemptor is None:
            continue
        pair = (client.pid, client.tid, server.pid, server.tid)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        findings.append(_make_inversion_finding(client, server, preemptor))
    return findings
