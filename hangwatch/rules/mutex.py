"""Mutex deadlock detection via thread-level MUTEX owner wait-for cycles."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from hangwatch.model import Finding, RuleConfig, Snapshot, Thread
from hangwatch.parsers.elf import symbol_at

_MIN_CYCLE_LEN = 2
ThreadKey = tuple[int, int]


def resolve_mutex_symbol(thread: Thread, binaries: dict[str, Path]) -> tuple[str | None, str]:
    """Resolve a thread's ``sync_obj`` + ``sync_off`` to ``(symbol_name, 'obj+off')``."""
    if not thread.sync_obj or not thread.sync_off:
        return None, ""
    loc = f"{thread.sync_obj}+{thread.sync_off}"
    binary = binaries.get(thread.sync_obj)
    if binary is None:
        return None, loc
    try:
        offset = int(thread.sync_off, 0)
    except ValueError:
        return None, loc
    return symbol_at(binary, offset), loc


def trusted_owner(thread: Thread, has_daemon: bool) -> bool:
    """A MUTEX owner is used from hangwatchd when present; pidin's is a fallback.

    pidin reads threads one by one, so two ordinary contended waits read a few
    microseconds apart can look like a cycle; the daemon confirms over scans.
    """
    return thread.mutex_owner_tid is not None and not (
        has_daemon and thread.owner_source == "pidin"
    )


def _build_mutex_graph(
    threads: list[Thread], has_daemon: bool = False
) -> dict[ThreadKey, set[ThreadKey]]:
    """Build directed ``(pid, tid) -> (owner_pid, owner_tid)`` edges for MUTEX waits."""
    graph: dict[ThreadKey, set[ThreadKey]] = defaultdict(set)
    for thread in threads:
        if (
            thread.state != "MUTEX"
            or thread.mutex_owner_tid is None
            or not trusted_owner(thread, has_daemon)
        ):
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


def _describe_waits(
    by_key: dict[ThreadKey, Thread], cycle: list[ThreadKey], binaries: dict[str, Path]
) -> tuple[list[str], list[str]]:
    """Build per-thread mutex wait descriptions and resolved ELF symbol names."""
    waits: list[str] = []
    names: list[str] = []
    for key in cycle:
        thread = by_key.get(key)
        if thread is None or thread.mutex_owner_tid is None:
            continue
        owner_key = (thread.blocked_int or thread.pid, thread.mutex_owner_tid)
        owner = by_key.get(owner_key)
        tname = thread.thread_name or f"tid:{thread.tid}"
        oname = (owner.thread_name if owner else "") or f"tid:{thread.mutex_owner_tid}"
        sym, loc = resolve_mutex_symbol(thread, binaries)
        if sym:
            waits.append(f"{tname} waits for {sym} ({loc}), held by {oname}")
            names.append(sym)
        elif loc:
            waits.append(f"{tname} waits for {loc}, held by {oname}")
    return waits, names


def _mutex_evidence(
    by_key: dict[ThreadKey, Thread], cycle: list[ThreadKey], waits: list[str]
) -> list[str]:
    """Collect wait descriptions plus thread lines, mutex address, and ``blocked for N s``."""
    lines = list(waits)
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


def _mutex_fix(resolved_names: list[str]) -> str:
    """Build lock-ordering fix text naming the exact mutexes when resolved."""
    unique = sorted(set(resolved_names))
    if len(unique) >= _MIN_CYCLE_LEN:
        return (
            f"Enforce a strict global lock acquisition order: take {unique[0]} before "
            f"{unique[1]} in both threads (or use pthread_mutex_trylock() / "
            "pthread_mutex_timedlock() with backoff)."
        )
    return (
        "Enforce a strict global lock acquisition order across all threads, or "
        "use pthread_mutex_trylock() / pthread_mutex_timedlock() with backoff "
        "and release locks before acquiring secondary locks."
    )


def check_mutex_deadlocks(snapshot: Snapshot, config: RuleConfig | None = None) -> list[Finding]:
    """Detect circular pthread mutex ownership deadlocks across threads."""
    binaries = dict(snapshot.symbol_binaries)
    if config:
        binaries.update({path.name: path for path in config.binaries})
        snapshot.symbol_binaries.update(binaries)
    by_key = {(t.pid, t.tid): t for t in snapshot.threads}
    findings: list[Finding] = []
    for cycle in _find_mutex_cycles(_build_mutex_graph(snapshot.threads, snapshot.has_daemon)):
        labels = [
            f"{snapshot.process_basename_for_pid(pid)}:{by_key[(pid, tid)].thread_name or tid}"
            f"({pid}:{tid})"
            if (pid, tid) in by_key
            else f"pid:{pid}:{tid}"
            for pid, tid in cycle
        ]
        chain = " <-> ".join(labels)
        persistence, daemon_note = _daemon_seen_for_cycle(snapshot, cycle)
        waits, resolved_names = _describe_waits(by_key, cycle, binaries)
        wait_prefix = f"{'; '.join(waits)}. " if waits else ""
        findings.append(
            Finding(
                rule_id="mutex_deadlock",
                severity="critical",
                title=f"Mutex deadlock: {chain}",
                evidence=_mutex_evidence(by_key, cycle, waits),
                explanation=(
                    f"{wait_prefix}Threads {chain} form a circular pthread_mutex_lock() wait "
                    f"cycle (lock-order inversion); root blocker: mutual mutex cycle ({chain})."
                ),
                fix=_mutex_fix(resolved_names),
                pids=sorted({pid for pid, _ in cycle}),
                persistence=persistence,
                root_blocker=f"mutual mutex cycle ({chain})",
                daemon_note=daemon_note,
            )
        )
    return findings
