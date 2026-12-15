"""Tests for T6: hostage client detection on synthetic and captured QNX snapshots."""

from __future__ import annotations

from pathlib import Path

import pytest

from hangwatch.collect import load_snapshot
from hangwatch.model import Snapshot, Thread
from hangwatch.report.svg import render_wait_for_svg
from hangwatch.rules import run_all
from hangwatch.verify import verify_folders

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def _has_valid_hostage_sample() -> bool:
    """Return True when samples/incident_hostage contains an actual STOPPED server capture."""
    pidin = SAMPLES / "incident_hostage" / "pidin_1.txt"
    return pidin.is_file() and "STOPPED" in pidin.read_text(encoding="utf-8", errors="replace")


def _hostage_threads(state: str = "SEND") -> list[Thread]:
    """Build a minimal client + fully STOPPED server thread list."""
    return [
        Thread(
            pid=2001,
            tid=1,
            process_name="deadlock_demo",
            thread_name="ipc_main",
            prio=10,
            policy="r",
            state=state,
            blocked_raw="2002",
            blocked_int=2002,
            raw_line=f"2001 1 deadlock_demo ipc_main 10r {state} 2002",
        ),
        Thread(
            pid=2002,
            tid=1,
            process_name="deadlock_demo",
            thread_name="ipc_main",
            prio=10,
            policy="r",
            state="STOPPED",
            blocked_raw="",
            blocked_int=None,
            raw_line="2002 1 deadlock_demo ipc_main 10r STOPPED",
        ),
    ]


def test_hostage_rule_detects_stopped_server_and_renders_svg() -> None:
    """Thread SEND/REPLY-blocked on a fully STOPPED server triggers hostage rule + SVG panel."""
    snap = Snapshot(source="synthetic", threads=_hostage_threads("SEND"), ncpus=2)
    findings = run_all(snap)
    hostage = [f for f in findings if f.rule_id == "hostage"]
    assert len(hostage) == 1
    assert hostage[0].severity == "high"
    assert "_NTO_CHF_UNBLOCK" in hostage[0].fix
    assert "TimerTimeout" in hostage[0].fix
    assert "HAM/SLM" in hostage[0].fix

    svg = render_wait_for_svg(snap, findings)
    assert "Hostage Client" in svg
    assert "STOPPED" in svg


def test_hostage_rule_upgrades_to_critical_when_persistent() -> None:
    """Hostage client persisting across 3 snapshots is upgraded from high to critical."""
    frames = [_hostage_threads("REPLY") for _ in range(3)]
    snap = Snapshot(source="synthetic", threads=frames[-1], thread_snapshots=frames, ncpus=2)
    findings = run_all(snap)
    hostage = [f for f in findings if f.rule_id == "hostage"]
    assert len(hostage) == 1
    assert hostage[0].severity == "critical"


def test_hostage_rule_ignores_partially_stopped_server() -> None:
    """No hostage finding when the server still has a non-STOPPED thread."""
    threads = _hostage_threads("REPLY")
    threads.append(
        Thread(
            pid=2002,
            tid=2,
            process_name="deadlock_demo",
            thread_name="ipc_server",
            prio=10,
            policy="r",
            state="RECEIVE",
            blocked_raw="1",
            blocked_int=1,
            raw_line="2002 2 deadlock_demo ipc_server 10r RECEIVE 1",
        )
    )
    snap = Snapshot(source="synthetic", threads=threads, ncpus=2)
    assert not [f for f in run_all(snap) if f.rule_id == "hostage"]


def test_hostage_verify_pair_on_pidin_folders(tmp_path: Path) -> None:
    """Before/after pidin folders verify hostage resolution cleanly."""
    header = (
        "     pid tid name                         "
        "thread name          prio STATE          Blocked\n"
    )
    bad_pidin = (
        header
        + "    2001   1 stem/bin/fixed/deadlock_demo "
        + "ipc_main              10r REPLY          2002\n"
        + "    2002   1 stem/bin/fixed/deadlock_demo ipc_main              10r STOPPED\n"
        + "    2002   2 stem/bin/fixed/deadlock_demo ipc_server            10r STOPPED\n"
    )
    good_pidin = (
        header
        + "    2001   1 stem/bin/fixed/deadlock_demo ipc_main              10r NANOSLEEP\n"
        + "    2002   1 stem/bin/fixed/deadlock_demo ipc_main              10r NANOSLEEP\n"
        + "    2002   2 stem/bin/fixed/deadlock_demo ipc_server            10r RECEIVE        1\n"
    )
    bad_dir = tmp_path / "hostage"
    good_dir = tmp_path / "hostage_fixed"
    bad_dir.mkdir()
    good_dir.mkdir()
    for idx in (1, 2, 3):
        (bad_dir / f"pidin_{idx}.txt").write_text(bad_pidin, encoding="utf-8")
        (good_dir / f"pidin_{idx}.txt").write_text(good_pidin, encoding="utf-8")

    result = verify_folders(bad_dir, good_dir)
    assert result.passed
    assert any(
        r.rule_id == "hostage" and r.severity == "critical" and r.status == "fixed"
        for r in result.rows
    )
    assert not [r for r in result.rows if r.status != "fixed"]


@pytest.mark.skipif(
    not _has_valid_hostage_sample(),
    reason="samples/incident_hostage needs live QNX recapture via WSL",
)
def test_real_incident_hostage_and_fixed_verify_pair() -> None:
    """Real QNX incident_hostage triggers persistent critical hostage; fixed pair verifies clean."""
    bad = SAMPLES / "incident_hostage"
    good = SAMPLES / "incident_hostage_fixed"
    bad_snap = load_snapshot(bad)
    bad_findings = run_all(bad_snap)
    hostage = [f for f in bad_findings if f.rule_id == "hostage"]
    assert len(hostage) == 1
    assert hostage[0].severity == "critical"

    good_snap = load_snapshot(good)
    good_findings = run_all(good_snap)
    assert not [f for f in good_findings if f.severity in {"critical", "high"}]

    result = verify_folders(bad, good)
    assert result.passed
