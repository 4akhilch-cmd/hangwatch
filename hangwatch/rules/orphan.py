"""Orphaned mutex: a thread waits for a mutex whose owner thread no longer exists.

There is no cycle, so a wait-for-graph search finds nothing. The owner thread id
comes from the mutex itself (``pidin`` ``pid-tid`` in the Blocked column, or
``hangwatchd`` reading the ``sync_t`` from ``/proc/<pid>/as``); if no thread with
that id is alive in the process, the waiter can never be woken.
"""

from __future__ import annotations

from hangwatch.model import Finding, Snapshot, Thread
from hangwatch.rules.mutex import resolve_mutex_symbol, trusted_owner


def _orphaned_waiters(threads: list[Thread], has_daemon: bool) -> list[Thread]:
    """MUTEX-blocked threads whose owner tid is absent from their process."""
    alive = {(t.pid, t.tid) for t in threads}
    return [
        t
        for t in threads
        if t.state == "MUTEX"
        and trusted_owner(t, has_daemon)
        and t.mutex_owner_tid is not None
        and t.mutex_owner_tid > 0
        and (t.pid, t.mutex_owner_tid) not in alive
    ]


def check_orphaned_mutexes(snapshot: Snapshot) -> list[Finding]:
    """Report every thread blocked on a mutex left locked by a thread that exited."""
    findings: list[Finding] = []
    for t in _orphaned_waiters(snapshot.threads, snapshot.has_daemon):
        proc = snapshot.process_basename_for_pid(t.pid)
        name, where = resolve_mutex_symbol(t, dict(snapshot.symbol_binaries))
        lock = f"{name} ({where})" if name else (where or t.sync_addr or "a mutex")
        who = f"{proc}:{t.thread_name or t.tid}({t.pid}:{t.tid})"
        findings.append(
            Finding(
                rule_id="orphaned_mutex",
                severity="critical",
                title=(
                    f"Orphaned mutex: {who} waits for {lock}, owner tid {t.mutex_owner_tid} exited"
                ),
                evidence=[
                    f"{who} state MUTEX on {t.sync_addr or lock}",
                    f"mutex owner tid {t.mutex_owner_tid}: no such thread in pid {t.pid}",
                    *([f"blocked for {t.blocked_ms // 1000} s"] if t.blocked_ms else []),
                ],
                explanation=(
                    f"Thread {t.mutex_owner_tid} of {proc} locked {lock} and exited without "
                    "unlocking it (typically an early return or error path). QNX does not "
                    f"release a normal mutex when its owner dies, so {who} waits forever. "
                    "There is no wait-for cycle, so a deadlock search alone misses it."
                ),
                fix=(
                    f"Unlock {name or 'the mutex'} on every exit path of the owner thread "
                    "(one cleanup label, or pthread_cleanup_push()), or make it robust: "
                    "pthread_mutexattr_setrobust(PTHREAD_MUTEX_ROBUST) and handle EOWNERDEAD "
                    "with pthread_mutex_consistent()."
                ),
                pids=[t.pid],
                root_blocker=f"exited owner tid {t.mutex_owner_tid} of {proc}",
            )
        )
    return findings
