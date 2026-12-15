"""Mutex deadlock detection via thread-level MUTEX owner wait-for cycles."""

from __future__ import annotations

from collections import defaultdict

from hangwatch.model import Finding, Snapshot, Thread

_MIN_CYCLE_LEN = 2
ThreadKey = tuple[int, int]


def _build_mutex_graph(threads: list[Thread]) -> dict[ThreadKey, set[ThreadKey]]:
    """Build directed ``(pid, tid) -> (owner_pid, owner_tid)`` edges for MUTEX waits."""
    graph: dict[ThreadKey, set[ThreadKey]] = defaultdict(set)
    for thread in threads:
        if thread.state != "MUTEX" or thread.mutex_owner_tid is None:
            continue
        owner_pid = thread.blocked_int or thread.pid
        owner_key = (owner_pid, thread.mutex_owner_tid)
        src_key = (thread.pid, thread.tid)
        if owner_key != src_key:
            graph[src_key].add(owner_key)
    return dict(graph)


def _pop_component(
    node: ThreadKey, stack: list[ThreadKey], on_stack: set[ThreadKey]
) -> list[ThreadKey]:
    """Pop one strongly connected component up to ``node`` from Tarjan's stack."""
    comp: list[ThreadKey] = []
    while True:
        member = stack.pop()
        on_stack.remove(member)
        comp.append(member)
        if member == node:
            return sorted(comp)


def _find_mutex_cycles(graph: dict[ThreadKey, set[ThreadKey]]) -> list[list[ThreadKey]]:
    """Find strongly connected components of size >= 2 in the mutex wait-for graph."""
    nodes = sorted(set(graph) | {dst for dsts in graph.values() for dst in dsts})
    index_map: dict[ThreadKey, int] = {}
    lowlink: dict[ThreadKey, int] = {}
    on_stack: set[ThreadKey] = set()
    stack: list[ThreadKey] = []
    cycles: list[list[ThreadKey]] = []

    def strongconnect(node: ThreadKey) -> None:
        index_map[node] = lowlink[node] = len(index_map)
        stack.append(node)
        on_stack.add(node)
        for neighbor in sorted(graph.get(node, set())):
            if neighbor not in index_map:
                strongconnect(neighbor)
                lowlink[node] = min(lowlink[node], lowlink[neighbor])
            elif neighbor in on_stack:
                lowlink[node] = min(lowlink[node], index_map[neighbor])
        if lowlink[node] == index_map[node]:
            comp = _pop_component(node, stack, on_stack)
            if len(comp) >= _MIN_CYCLE_LEN:
                cycles.append(comp)

    for node in nodes:
        if node not in index_map:
            strongconnect(node)
    return cycles


def _daemon_seen_for_cycle(snapshot: Snapshot, cycle: list[ThreadKey]) -> tuple[str, str]:
    """Return ``(persistence, daemon_note)`` from matching ``hangwatchd`` cycle metadata."""
    cycle_set = set(cycle)
    for dcycle in snapshot.daemon_cycles:
        if dcycle.kind == "mutex" and set(dcycle.members) == cycle_set:
            note = f"Confirmed on target by hangwatchd: seen in {dcycle.seen} consecutive 1 s scans"
            return f"{dcycle.seen} consecutive daemon scans", note
    return "", ""


def _mutex_evidence(by_key: dict[ThreadKey, Thread], cycle: list[ThreadKey]) -> list[str]:
    """Collect thread lines plus mutex address (``sync``) and ``blocked for N s`` details."""
    lines: list[str] = []
    for key in cycle:
        thread = by_key.get(key)
        if thread is None:
            continue
        extras: list[str] = []
        if thread.sync_addr:
            extras.append(f"mutex={thread.sync_addr}")
        if thread.blocked_ms > 0:
            extras.append(f"blocked for {round(thread.blocked_ms / 1000)} s")
        suffix = f"  [{', '.join(extras)}]" if extras else ""
        lines.append(f"{thread.raw_line}{suffix}")
    return lines


def check_mutex_deadlocks(snapshot: Snapshot) -> list[Finding]:
    """Detect circular pthread mutex ownership deadlocks across threads."""
    graph = _build_mutex_graph(snapshot.threads)
    cycles = _find_mutex_cycles(graph)
    by_key = {(t.pid, t.tid): t for t in snapshot.threads}
    findings: list[Finding] = []
    for cycle in cycles:
        labels = [
            f"{snapshot.process_basename_for_pid(pid)}:{by_key[(pid, tid)].thread_name or tid}"
            f"({pid}:{tid})"
            if (pid, tid) in by_key
            else f"pid:{pid}:{tid}"
            for pid, tid in cycle
        ]
        chain = " <-> ".join(labels)
        persistence, daemon_note = _daemon_seen_for_cycle(snapshot, cycle)
        pids = sorted({pid for pid, _ in cycle})
        findings.append(
            Finding(
                rule_id="mutex_deadlock",
                severity="critical",
                title=f"Mutex deadlock: {chain}",
                evidence=_mutex_evidence(by_key, cycle),
                explanation=(
                    f"Threads {chain} form a circular pthread_mutex_lock() wait cycle "
                    f"(lock-order inversion); root blocker: mutual mutex cycle ({chain})."
                ),
                fix=(
                    "Enforce a strict global lock acquisition order across all threads, or "
                    "use pthread_mutex_trylock() / pthread_mutex_timedlock() with backoff "
                    "and release locks before acquiring secondary locks."
                ),
                pids=pids,
                persistence=persistence,
                root_blocker=f"mutual mutex cycle ({chain})",
                daemon_note=daemon_note,
            )
        )
    return findings
