"""Tests for real-sample SVG panels (orphan, hostage, inversion), verify header, and edge paths."""

from __future__ import annotations

from pathlib import Path

from hangwatch.collect import load_snapshot
from hangwatch.model import Finding, Snapshot, Thread
from hangwatch.report.html import render_html_report
from hangwatch.report.svg import render_wait_for_svg
from hangwatch.rules import run_all
from hangwatch.verify import render_verify_html, verify_folders

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def test_real_orphan_svg_and_html_verdict() -> None:
    """Real samples/incident_orphan renders Orphaned Mutex SVG panel and exact verdict."""
    snap = load_snapshot(SAMPLES / "incident_orphan")
    findings = run_all(snap)
    svg = render_wait_for_svg(snap, findings)
    assert "Orphaned Mutex" in svg
    assert "calib_lock" in svg
    assert "EXITED OWNER" in svg
    assert "max-width:660px" in svg

    html = render_html_report(snap, findings)
    assert "1 orphaned mutex." in html


def test_real_hostage_svg_and_html_verdict() -> None:
    """Real samples/incident_hostage renders Hostage Client SVG panel and exact verdict."""
    snap = load_snapshot(SAMPLES / "incident_hostage")
    findings = run_all(snap)
    svg = render_wait_for_svg(snap, findings)
    assert "Hostage Client" in svg
    assert "REPLY -&gt; STOPPED" in svg or "REPLY -> STOPPED" in svg
    assert "HOSTAGE" in svg
    assert "STOPPED" in svg

    html = render_html_report(snap, findings)
    assert "1 hostage client." in html


def test_real_inversion_svg_and_verify_header_tagline() -> None:
    """Real samples/incident_inversion renders Priority Inversion SVG; verify HTML has tagline."""
    snap = load_snapshot(SAMPLES / "incident_inversion")
    findings = run_all(snap)
    svg = render_wait_for_svg(snap, findings)
    assert "Priority Inversion" in svg
    assert "INVERTED" in svg
    assert "preempts server of 40f" in svg

    verify_html = render_verify_html(
        verify_folders(SAMPLES / "incident_bugs", SAMPLES / "incident_fixed")
    )
    assert "Real-capture examples:" in verify_html
    assert "Try your own capture" in verify_html
    assert "orphan.html" in verify_html
    assert "hostage.html" in verify_html


def test_hostage_deduplicates_multiple_threads_in_same_client_pid() -> None:
    """Two threads in the same client PID blocked on one STOPPED server emit one hostage finding."""
    t1 = Thread(100, 1, "cli", "w1", 10, "r", "SEND", "200", 200, "100 1 cli w1 10r SEND 200")
    t2 = Thread(100, 2, "cli", "w2", 10, "r", "REPLY", "200", 200, "100 2 cli w2 10r REPLY 200")
    srv = Thread(200, 1, "srv", "main", 10, "r", "STOPPED", "", None, "200 1 srv main 10r STOPPED")
    snap = Snapshot(source="synthetic", threads=[t1, t2, srv], ncpus=2)
    hostages = [f for f in run_all(snap) if f.rule_id == "hostage"]
    assert len(hostages) == 1


def test_svg_panel_defensive_fallbacks_and_plain_mutex_label() -> None:
    """SVG panel builders skip mismatched findings cleanly and fall back when sync_obj is empty."""
    empty_snap = Snapshot(source="empty", threads=[], ncpus=1)
    dummy_findings = [
        Finding("deadlock", "critical", "d", [], "", "", pids=[1]),
        Finding("mutex_deadlock", "critical", "m", [], "", "", pids=[1]),
        Finding("orphaned_mutex", "critical", "o", [], "", "", pids=[1]),
        Finding("starvation", "high", "s", [], "", "", pids=[1]),
        Finding("priority_inversion", "high", "p", [], "", "", pids=[1]),
        Finding("hostage", "high", "h", [], "", "", pids=[1]),
    ]
    assert "No active deadlock" in render_wait_for_svg(empty_snap, dummy_findings)

    m1 = Thread(10, 1, "app", "t1", 10, "r", "MUTEX", "mutex_owner=2", None, "m1", None, 2)
    m2 = Thread(10, 2, "app", "t2", 10, "r", "MUTEX", "mutex_owner=1", None, "m2", None, 1)
    snap = Snapshot(source="plain", threads=[m1, m2], ncpus=2)
    svg = render_wait_for_svg(snap, [Finding("mutex_deadlock", "critical", "m", [], "", "", [10])])
    assert "waits for mutex owned by" in svg
