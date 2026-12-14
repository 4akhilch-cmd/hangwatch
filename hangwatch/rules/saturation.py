"""Server saturation detection: clients SEND-blocked on a server with no RECEIVE thread."""

from __future__ import annotations

from collections import defaultdict

from hangwatch.model import Finding, Snapshot, Thread
from hangwatch.rules.blame import trace_blame_chain
from hangwatch.rules.deadlock import build_wait_for_graph, find_cycles


def _make_saturation_finding(
    snapshot: Snapshot,
    server_pid: int,
    clients: list[Thread],
    server_threads: list[Thread],
) -> Finding:
    """Build a :class:`Finding` for a saturated IPC server."""
    blame = trace_blame_chain(snapshot, clients[0])
    proc_name = snapshot.process_basename_for_pid(server_pid)
    evidence = [c.raw_line for c in clients[:3]] + [t.raw_line for t in server_threads[:3]]
    pids = sorted({server_pid, *(c.pid for c in clients)})
    return Finding(
        rule_id="server_saturation",
        severity="high",
        title=(
            f"Server saturation: {proc_name}({server_pid}) has no thread waiting "
            f"in MsgReceive; {len(clients)} client(s) queued"
        ),
        evidence=evidence,
        explanation=(
            f"Process '{proc_name}' (pid {server_pid}) has {len(clients)} client "
            "thread(s) SEND-blocked on it while zero server threads are in RECEIVE "
            f"state; root blocker: {blame.root_label}."
        ),
        fix=(
            "Increase the resource manager thread pool (thread_pool_attr_t hi_water/"
            "maximum) or offload slow work from MsgReceive() handlers so a worker "
            "stays available to service incoming IPC messages."
        ),
        pids=pids,
        root_blocker=blame.root_label,
    )


def check_server_saturation(snapshot: Snapshot) -> list[Finding]:
    """Flag servers with SEND-blocked clients when no server thread is in RECEIVE."""
    graph = build_wait_for_graph(snapshot.threads)
    cycle_pids = {pid for cycle in find_cycles(graph) for pid in cycle}

    threads_by_pid: dict[int, list[Thread]] = defaultdict(list)
    send_waiters: dict[int, list[Thread]] = defaultdict(list)
    for thread in snapshot.threads:
        threads_by_pid[thread.pid].append(thread)
        if thread.state == "SEND" and thread.blocked_int is not None:
            send_waiters[thread.blocked_int].append(thread)

    findings: list[Finding] = []
    for server_pid, clients in sorted(send_waiters.items()):
        if server_pid in cycle_pids:
            continue
        server_threads = threads_by_pid.get(server_pid, [])
        if not server_threads or any(t.state == "RECEIVE" for t in server_threads):
            continue
        findings.append(_make_saturation_finding(snapshot, server_pid, clients, server_threads))
    return findings
