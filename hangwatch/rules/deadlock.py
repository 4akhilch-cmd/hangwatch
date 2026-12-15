"""IPC deadlock detection via process-level wait-for graph cycle analysis."""

from __future__ import annotations

from collections import defaultdict

from hangwatch.model import Finding, Snapshot, Thread

_IPC_WAIT_STATES = frozenset({"SEND", "REPLY"})
_MIN_CYCLE_LEN = 2


def build_wait_for_graph(threads: list[Thread]) -> dict[int, set[int]]:
    """Build a directed process wait-for graph from SEND/REPLY blocked threads.

    A SEND edge only blocks if no thread of the target is waiting in ``MsgReceive()``
    (state RECEIVE): otherwise the message is received at once and the wait is transient.
    """
    graph: dict[int, set[int]] = defaultdict(set)
    receiving = {t.pid for t in threads if t.state == "RECEIVE"}
    for thread in threads:
        if thread.state in _IPC_WAIT_STATES and thread.blocked_int is not None:
            target_pid = thread.blocked_int
            if thread.state == "SEND" and target_pid in receiving:
                continue
            if target_pid != thread.pid:
                graph[thread.pid].add(target_pid)
    return dict(graph)


def _tarjan_scc(graph: dict[int, set[int]]) -> list[list[int]]:
    """Compute strongly connected components using iterative-safe Tarjan DFS."""
    nodes = sorted(set(graph) | {dst for dsts in graph.values() for dst in dsts})
    index_map: dict[int, int] = {}
    lowlink: dict[int, int] = {}
    on_stack: set[int] = set()
    stack: list[int] = []
    sccs: list[list[int]] = []
    counter = 0

    def strongconnect(node: int) -> None:
        nonlocal counter
        index_map[node] = counter
        lowlink[node] = counter
        counter += 1
        stack.append(node)
        on_stack.add(node)

        for neighbor in sorted(graph.get(node, set())):
            if neighbor not in index_map:
                strongconnect(neighbor)
                lowlink[node] = min(lowlink[node], lowlink[neighbor])
            elif neighbor in on_stack:
                lowlink[node] = min(lowlink[node], index_map[neighbor])

        if lowlink[node] == index_map[node]:
            component: list[int] = []
            while True:
                member = stack.pop()
                on_stack.remove(member)
                component.append(member)
                if member == node:
                    break
            sccs.append(sorted(component))

    for node in nodes:
        if node not in index_map:
            strongconnect(node)
    return sccs


def find_cycles(graph: dict[int, set[int]]) -> list[list[int]]:
    """Return all wait-for cycles (strongly connected components of size >= 2)."""
    return [scc for scc in _tarjan_scc(graph) if len(scc) >= _MIN_CYCLE_LEN]


def _cycle_evidence(threads: list[Thread], cycle_pids: set[int]) -> list[str]:
    """Collect ``pidin`` rows for SEND/REPLY edges inside ``cycle_pids``."""
    return [
        thread.raw_line
        for thread in threads
        if thread.pid in cycle_pids
        and thread.state in _IPC_WAIT_STATES
        and thread.blocked_int in cycle_pids
    ]


def _daemon_ipc_note(snapshot: Snapshot, cycle_set: set[int]) -> str:
    """Return on-target ``hangwatchd`` confirmation note if this IPC cycle was scanned."""
    for dcycle in snapshot.daemon_cycles:
        if dcycle.kind == "ipc" and {pid for pid, _ in dcycle.members} == cycle_set:
            return f"Confirmed on target by hangwatchd: seen in {dcycle.seen} consecutive 1 s scans"
    return ""


def check_deadlocks(snapshot: Snapshot) -> list[Finding]:
    """Detect circular IPC SEND/REPLY wait-for deadlocks in ``snapshot``."""
    graph = build_wait_for_graph(snapshot.threads)
    cycles = find_cycles(graph)
    findings: list[Finding] = []
    for cycle in cycles:
        cycle_set = set(cycle)
        names = [f"{snapshot.process_basename_for_pid(pid)}({pid})" for pid in cycle]
        chain = " <-> ".join(names)
        findings.append(
            Finding(
                rule_id="deadlock",
                severity="critical",
                title=f"IPC deadlock cycle: {chain}",
                evidence=_cycle_evidence(snapshot.threads, cycle_set),
                explanation=(
                    "Both sides called MsgSend() before MsgReceive(), creating a circular "
                    "SEND/REPLY wait-for dependency where neither process can make progress; "
                    f"root blocker: mutual cycle ({chain})."
                ),
                fix=(
                    "Serve each IPC channel in a dedicated MsgReceive() worker thread, use "
                    "non-blocking MsgSendPulse() or TimerTimeout() with "
                    "_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY, or enforce a strict client/server "
                    "call hierarchy."
                ),
                pids=cycle,
                root_blocker=f"mutual cycle ({chain})",
                daemon_note=_daemon_ipc_note(snapshot, cycle_set),
            )
        )
    return findings
