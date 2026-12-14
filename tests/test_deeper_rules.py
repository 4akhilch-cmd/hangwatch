"""Tests for deeper QNX rules: hangwatchd parser, mutex deadlocks, server saturation, blame."""

from __future__ import annotations

import shutil
from pathlib import Path

from hangwatch.collect import load_snapshot
from hangwatch.model import RuleConfig, Snapshot, Thread
from hangwatch.parsers.hangwatchd import parse_hangwatchd
from hangwatch.report.svg import render_wait_for_svg
from hangwatch.rules import run_all
from hangwatch.rules.blame import find_root_blockers, trace_blame_chain
from hangwatch.rules.saturation import check_server_saturation

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
MUTEX_FIXTURE = FIXTURES / "hangwatchd_mutex.json"
EXPECTED_MUTEX_PID = 204801
EXPECTED_ROOT_PID = 300
EXPECTED_NCPUS = 2


def test_hangwatchd_parser_and_mutex_deadlock(tmp_path: Path) -> None:
    """hangwatchd_mutex.json parses cleanly and triggers a critical mutex deadlock."""
    parsed = parse_hangwatchd(MUTEX_FIXTURE.read_text(encoding="utf-8"))
    assert parsed is not None
    assert parsed.ncpus == EXPECTED_NCPUS
    assert len(parsed.cycles) == 1
    assert parse_hangwatchd("not json") is None

    shutil.copy2(MUTEX_FIXTURE, tmp_path / "hangwatch.json")
    snapshot = load_snapshot(tmp_path)
    findings = run_all(snapshot, RuleConfig())
    mutex_findings = [f for f in findings if f.rule_id == "mutex_deadlock"]
    assert len(mutex_findings) == 1
    assert mutex_findings[0].severity == "critical"
    assert mutex_findings[0].pids == [EXPECTED_MUTEX_PID]
    assert "6 consecutive daemon scans" in mutex_findings[0].persistence
    assert "root blocker:" in mutex_findings[0].explanation


def test_server_saturation_rule() -> None:
    """Clients SEND-blocked on a server with zero RECEIVE threads trigger server_saturation."""
    threads = [
        Thread(
            100, 1, "bin/client_a", "req", 10, "r", "SEND", "500", 500, "100 1 client_a SEND 500"
        ),
        Thread(
            101, 1, "bin/client_b", "req", 10, "r", "SEND", "500", 500, "101 1 client_b SEND 500"
        ),
        Thread(
            500,
            1,
            "bin/storage_srv",
            "worker",
            10,
            "r",
            "RUNNING",
            "",
            None,
            "500 1 storage RUNNING",
        ),
    ]
    snapshot = Snapshot(source="synthetic", threads=threads)
    findings = check_server_saturation(snapshot)
    assert len(findings) == 1
    assert findings[0].severity == "high"
    assert "storage_srv(500)" in findings[0].title
    assert "2 client(s) queued" in findings[0].title
    assert "root blocker:" in findings[0].explanation


def test_blame_chain_and_svg_root_marker() -> None:
    """Blame chain follows A -> B -> C (RUNNING) and SVG marks C as [ROOT]."""
    threads = [
        Thread(100, 1, "bin/app", "main", 10, "r", "SEND", "200", 200, "100 1 app SEND 200"),
        Thread(200, 1, "bin/mid", "svc", 10, "r", "REPLY", "300", 300, "200 1 mid REPLY 300"),
        Thread(300, 1, "bin/drv", "io", 10, "r", "RUNNING", "", None, "300 1 drv RUNNING"),
    ]
    snapshot = Snapshot(source="synthetic", threads=threads)
    blame = trace_blame_chain(snapshot, threads[0])
    assert not blame.is_cycle
    assert blame.root_pid == EXPECTED_ROOT_PID
    assert "drv:io(300:1)" in blame.root_label
    assert EXPECTED_ROOT_PID in find_root_blockers(snapshot)

    svg = render_wait_for_svg(snapshot)
    assert "[ROOT]" in svg
