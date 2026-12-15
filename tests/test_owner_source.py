"""Mutex owners from hangwatchd win over pidin's; daemon CPU progress clears starvation."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

from hangwatch.collect import load_snapshot
from hangwatch.model import RuleConfig, Snapshot, Thread
from hangwatch.rules import run_all
from hangwatch.rules.mutex import check_mutex_deadlocks
from hangwatch.rules.starvation import check_starvation

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def _mutex(tid: int, owner: int) -> Thread:
    return Thread(
        pid=7,
        tid=tid,
        process_name="svc",
        thread_name=f"t{tid}",
        prio=10,
        policy="r",
        state="MUTEX",
        blocked_raw=f"(0x10) 7-{owner:02d} #0",
        blocked_int=7,
        raw_line="",
        mutex_owner_tid=owner,
        sync_addr="0x10",
        owner_source="pidin",
    )


def test_pidin_owner_cycle_ignored_when_daemon_present() -> None:
    """pidin reads threads one at a time: a cycle seen only there is not trusted."""
    threads = [_mutex(2, 3), _mutex(3, 2)]
    assert check_mutex_deadlocks(Snapshot(source="x", threads=threads, has_daemon=True)) == []
    assert len(check_mutex_deadlocks(Snapshot(source="x", threads=threads))) == 1


def test_mutex_deadlock_from_pidin_alone(tmp_path: Path) -> None:
    for src in (SAMPLES / "incident_bugs").glob("pidin_*.txt"):
        shutil.copy(src, tmp_path / src.name)
    rules = {f.rule_id for f in run_all(load_snapshot(tmp_path))}
    assert {"deadlock", "mutex_deadlock"} <= rules


def test_starvation_needs_daemon_no_progress() -> None:
    """With hangwatchd data, a READY thread it saw make CPU progress is not starved."""
    snap = load_snapshot(SAMPLES / "incident_bugs")
    cfg = RuleConfig()
    assert check_starvation(snap, cfg)
    progressed = [replace(t, ready_scans=0) for t in snap.threads]
    assert check_starvation(replace(snap, threads=progressed), cfg) == []
