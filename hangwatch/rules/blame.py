"""Blame chain traversal for SEND, REPLY, and MUTEX-blocked QNX threads."""

from __future__ import annotations

from dataclasses import dataclass

from hangwatch.model import Snapshot, Thread

_BLOCKED_STATES = frozenset({"SEND", "REPLY", "MUTEX"})


@dataclass(frozen=True)
class BlameChain:
    """Result of following blocked-on edges from a thread to its root blocker."""

    root_pid: int | None
    root_label: str
    chain: list[str]
    is_cycle: bool


def _thread_label(snapshot: Snapshot, thread: Thread) -> str:
    """Format a concise label ``proc:thread(pid:tid)`` for a thread."""
    proc = snapshot.process_basename_for_pid(thread.pid)
    if thread.thread_name:
        return f"{proc}:{thread.thread_name}({thread.pid}:{thread.tid})"
    return f"{proc}({thread.pid}:{thread.tid})"


def _next_blocker(
    thread: Thread,
    by_pid_tid: dict[tuple[int, int], Thread],
    by_pid: dict[int, list[Thread]],
) -> Thread | None:
    """Resolve the next thread in the blocked-on chain, or ``None`` if at root."""
    if thread.state == "MUTEX" and thread.mutex_owner_tid is not None:
        owner_pid = thread.blocked_int or thread.pid
        return by_pid_tid.get((owner_pid, thread.mutex_owner_tid))
    if thread.state in {"SEND", "REPLY"} and thread.blocked_int is not None:
        if thread.blocked_tid is not None:
            target = by_pid_tid.get((thread.blocked_int, thread.blocked_tid))
            if target is not None:
                return target
        candidates = by_pid.get(thread.blocked_int, [])
        if not candidates:
            return None
        for cand in candidates:
            if cand.state in _BLOCKED_STATES:
                return cand
        return candidates[0]
    return None


def trace_blame_chain(snapshot: Snapshot, start: Thread) -> BlameChain:
    """Follow SEND/REPLY/MUTEX edges from ``start`` until a root blocker or cycle."""
    by_pid_tid = {(t.pid, t.tid): t for t in snapshot.threads}
    by_pid: dict[int, list[Thread]] = {}
    for thread in snapshot.threads:
        by_pid.setdefault(thread.pid, []).append(thread)

    visited: set[tuple[int, int]] = set()
    chain: list[str] = []
    current: Thread | None = start
    last_thread = start

    while current is not None:
        key = (current.pid, current.tid)
        if key in visited:
            chain.append(_thread_label(snapshot, current))
            return BlameChain(
                root_pid=current.pid,
                root_label=f"cycle at {_thread_label(snapshot, current)}",
                chain=chain,
                is_cycle=True,
            )
        visited.add(key)
        chain.append(_thread_label(snapshot, current))
        last_thread = current
        if current.state not in _BLOCKED_STATES:
            break
        current = _next_blocker(current, by_pid_tid, by_pid)

    return BlameChain(
        root_pid=last_thread.pid,
        root_label=_thread_label(snapshot, last_thread),
        chain=chain,
        is_cycle=False,
    )


def find_root_blockers(snapshot: Snapshot) -> set[int]:
    """Return PIDs that act as non-cyclic root blockers for SEND/REPLY/MUTEX chains."""
    roots: set[int] = set()
    for thread in snapshot.threads:
        if thread.state not in _BLOCKED_STATES:
            continue
        blame = trace_blame_chain(snapshot, thread)
        if not blame.is_cycle and blame.root_pid is not None and blame.root_pid != thread.pid:
            roots.add(blame.root_pid)
    return roots
