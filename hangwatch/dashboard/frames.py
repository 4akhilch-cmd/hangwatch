"""Frame builders and replay loaders for the Hangwatch live dashboard."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from hangwatch.collect import load_snapshot
from hangwatch.dashboard.enrich import (
    debounce_frames,
    enrich_frames_with_symbols,
    sort_and_filter_cpu,
)
from hangwatch.model import Finding, RuleConfig, Snapshot, Thread
from hangwatch.rules import run_all
from hangwatch.rules.mutex import resolve_mutex_symbol

_INTERESTING_STATES = frozenset({"SEND", "REPLY", "MUTEX", "READY", "RUNNING", "STOPPED"})
_DEMO_PROCS = frozenset(
    {"deadlock_demo", "mutex_demo", "hog_demo", "inversion_demo", "orphan_demo", "hangwatchd"}
)
_MAX_THREADS = 24


def _thread_dict(snapshot: Snapshot, thread: Thread) -> dict[str, Any]:
    """Serialize one thread with resolved mutex symbol name for the dashboard UI."""
    proc = Path(thread.process_name).name or thread.process_name
    sym, loc = resolve_mutex_symbol(thread, snapshot.symbol_binaries)
    return {
        "pid": thread.pid,
        "tid": thread.tid,
        "proc": proc,
        "thread": thread.thread_name or f"tid:{thread.tid}",
        "prio": thread.prio,
        "policy": thread.policy,
        "state": thread.state,
        "blocked_int": thread.blocked_int,
        "mutex_owner_tid": thread.mutex_owner_tid,
        "mutex_name": sym or loc or thread.sync_addr,
        "mutex_symbol": sym or "",
        "mutex_raw": loc or thread.sync_addr,
        "blocked_ms": thread.blocked_ms,
        "ready_scans": thread.ready_scans,
    }


def _select_threads(snapshot: Snapshot, involved_pids: set[int]) -> list[Thread]:
    """Select demo, involved, and non-idle active threads for the swimlane view."""
    chosen: list[Thread] = []
    seen: set[tuple[int, int]] = set()
    for thread in snapshot.threads:
        key = (thread.pid, thread.tid)
        if key in seen or thread.prio == 0:
            continue
        proc = Path(thread.process_name).name
        if thread.pid in involved_pids or proc in _DEMO_PROCS:
            chosen.append(thread)
            seen.add(key)
    if len(chosen) < _MAX_THREADS:
        for thread in snapshot.threads:
            key = (thread.pid, thread.tid)
            if key in seen or thread.prio == 0 or thread.state not in _INTERESTING_STATES:
                continue
            chosen.append(thread)
            seen.add(key)
            if len(chosen) >= _MAX_THREADS:
                break
    return chosen


def _cpu_summary(snapshot: Snapshot) -> list[dict[str, Any]]:
    """Return top non-idle, non-zero CPU consumers sorted by load."""
    rows = [
        {
            "pid": p.pid,
            "name": snapshot.process_basename_for_pid(p.pid),
            "cpu_equiv": round(p.cpu_equiv, 2),
            "sys_pct": round(p.sys_pct, 1),
        }
        for p in snapshot.cpu
        if not p.is_idle
    ]
    return sort_and_filter_cpu(rows)


def build_frame(
    snapshot: Snapshot,
    scan: int,
    t: float,
    findings: list[Finding] | None = None,
) -> dict[str, Any]:
    """Build one JSON dashboard frame matching the ``/events`` SSE schema."""
    active = findings if findings is not None else run_all(snapshot, RuleConfig())
    involved = {pid for f in active for pid in f.pids}
    crit = sum(1 for f in active if f.severity == "critical")
    high = sum(1 for f in active if f.severity == "high")
    release = snapshot.info.release or "8.0.0"
    arch = snapshot.info.cpu or "x86_64"
    return {
        "t": round(t, 2),
        "scan": scan,
        "target": f"QNX {release} {arch}",
        "source": "hangwatchd + pidin" if snapshot.has_daemon else "pidin only",
        "ncpus": snapshot.ncpus,
        "trace_path": snapshot.trace_path,
        "total_threads": len(snapshot.threads),
        "total_procs": len({th.pid for th in snapshot.threads}),
        "threads": [_thread_dict(snapshot, th) for th in _select_threads(snapshot, involved)],
        "cycles": [asdict(c) for c in snapshot.daemon_cycles],
        "findings": [asdict(f) for f in active if f.severity != "low"],
        "cpu": _cpu_summary(snapshot),
        "gate": {
            "status": "BLOCKED" if (crit + high) > 0 else "PASS",
            "critical": crit,
            "high": high,
        },
    }


def frames_from_capture(
    folder: Path, start_scan: int = 1, t_offset: float = 0.0
) -> list[dict[str, Any]]:
    """Build one dashboard frame per snapshot in a capture folder."""
    snap = load_snapshot(folder)
    raw_frames = snap.thread_snapshots or ([snap.threads] if snap.threads else [])
    out: list[dict[str, Any]] = []
    for idx, frame_threads in enumerate(raw_frames):
        sub_snap = replace(
            snap,
            threads=frame_threads,
            thread_snapshots=raw_frames[: idx + 1],
        )
        out.append(
            build_frame(
                sub_snap,
                scan=start_scan + idx,
                t=t_offset + idx * snap.interval_s,
            )
        )
    return out


def load_replay_session(
    folder: Path, binaries_dir: Path | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load a recorded session (``session.json`` + ``frames/*.json``) or a capture folder."""
    session_file = folder / "session.json"
    frames_dir = folder / "frames"
    if session_file.is_file() and frames_dir.is_dir():
        meta: dict[str, Any] = json.loads(session_file.read_text(encoding="utf-8"))
        frames = [
            json.loads(p.read_text(encoding="utf-8")) for p in sorted(frames_dir.glob("*.json"))
        ]
        if binaries_dir is not None:
            frames = enrich_frames_with_symbols(frames, binaries_dir)
        frames = debounce_frames(frames)
        return meta, frames
    frames = frames_from_capture(folder)
    if binaries_dir is not None:
        frames = enrich_frames_with_symbols(frames, binaries_dir)
    meta = {
        "target": frames[0]["target"] if frames else "QNX 8.0.0 x86_64",
        "interval_s": 2.0,
        "frame_count": len(frames),
        "source": folder.as_posix(),
    }
    return meta, frames
