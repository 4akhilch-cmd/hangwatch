"""Parser for on-target ``hangwatchd`` JSON snapshots (``cat /dev/hangwatch``)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from hangwatch.model import DaemonCycle, Thread


@dataclass(frozen=True)
class DaemonSnapshot:
    """Parsed payload from a ``hangwatchd`` JSON document."""

    uptime_ms: int
    ncpus: int
    threads: list[Thread]
    cycles: list[DaemonCycle]
    trace: str = ""


def _format_blocked(state: str, blocked_pid: int, mutex_owner_tid: int) -> str:
    """Format the display string for a thread's blocked-on target."""
    if state == "MUTEX" and mutex_owner_tid > 0:
        return f"mutex_owner={mutex_owner_tid}"
    return str(blocked_pid) if blocked_pid > 0 else ""


def _parse_thread(item: dict[str, Any], source_ref: str = "") -> Thread:
    """Convert one ``hangwatchd`` thread dict into a :class:`Thread`."""
    pid, tid = int(item["pid"]), int(item["tid"])
    proc, tname = str(item.get("proc", "")), str(item.get("thread", ""))
    prio, policy = int(item.get("prio", 0)), str(item.get("policy", "")).lower()
    state = str(item.get("state", ""))
    blocked_pid = int(item.get("blocked_pid", 0))
    blocked_tid = int(item.get("blocked_tid", 0))
    mutex_owner_tid = int(item.get("mutex_owner_tid", 0))
    raw_sync = str(item.get("sync", "")).strip()
    raw_obj = str(item.get("sync_obj", "")).strip()
    raw_off = str(item.get("sync_off", "")).strip()
    blocked_raw = _format_blocked(state, blocked_pid, mutex_owner_tid)
    raw_line = (
        f"{pid:8d} {tid:3d} {proc:<28s} {tname:<20s} "
        f"{prio:>3d}{policy:<1s} {state:<14s} {blocked_raw}"
    ).rstrip()
    return Thread(
        pid=pid,
        tid=tid,
        process_name=proc,
        thread_name=tname,
        prio=prio,
        policy=policy,
        state=state,
        blocked_raw=blocked_raw,
        blocked_int=blocked_pid if blocked_pid > 0 else None,
        raw_line=raw_line,
        blocked_tid=blocked_tid if blocked_tid > 0 else None,
        mutex_owner_tid=mutex_owner_tid if mutex_owner_tid > 0 else None,
        sync_addr="" if raw_sync in {"", "0"} else raw_sync,
        sync_obj=raw_obj,
        sync_off="" if raw_off in {"", "0"} else raw_off,
        blocked_ms=int(item.get("blocked_ms", 0)),
        ready_scans=int(item.get("ready_scans", 0)),
        owner_source="daemon" if mutex_owner_tid > 0 else "",
        source_ref=source_ref,
    )


_PAIR_LEN = 2


def _parse_cycle(item: dict[str, Any], source_ref: str = "") -> DaemonCycle:
    """Convert one ``hangwatchd`` cycle dict into a :class:`DaemonCycle`."""
    raw_members = item.get("members", [])
    members = [(int(pair[0]), int(pair[1])) for pair in raw_members if len(pair) >= _PAIR_LEN]
    return DaemonCycle(
        kind=str(item.get("kind", "ipc")),
        members=members,
        seen=int(item.get("seen", 1)),
        source_ref=source_ref,
    )


def parse_hangwatchd(text: str, source_file: str = "hangwatch.json") -> DaemonSnapshot | None:
    """Parse ``hangwatch.json`` text into a :class:`DaemonSnapshot`, or ``None`` if invalid."""
    if not text.strip():
        return None
    try:
        data: Any = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "threads" not in data:
        return None
    raw_threads = data.get("threads", [])
    raw_cycles = data.get("cycles", [])
    threads = [
        _parse_thread(item, source_ref=f"{source_file}: threads[{idx}]")
        for idx, item in enumerate(raw_threads)
        if isinstance(item, dict)
    ]
    cycles = [
        _parse_cycle(item, source_ref=f"{source_file}: cycles[{idx}]")
        for idx, item in enumerate(raw_cycles)
        if isinstance(item, dict)
    ]
    return DaemonSnapshot(
        uptime_ms=int(data.get("uptime_ms", 0)),
        ncpus=max(1, int(data.get("ncpus", 1))),
        threads=threads,
        cycles=cycles,
        trace=str(data.get("trace", "")).strip(),
    )
