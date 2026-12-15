"""Tests for terminal report, HTML/SVG report, and Typer CLI."""

from __future__ import annotations

import json
import re
from html import escape
from io import StringIO
from pathlib import Path

from rich.console import Console
from typer.testing import CliRunner

from hangwatch.cli import app
from hangwatch.collect import load_snapshot
from hangwatch.model import Snapshot
from hangwatch.report import ReportOptions, build_verdict, render_html_report, render_text_report
from hangwatch.report.svg import render_wait_for_svg
from hangwatch.rules import run_all

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"
INCIDENT_DIR = ROOT / "samples" / "incident_bugs"

CRITICAL_EXIT = 2


def test_svg_shows_only_incident_nodes_mutex_and_legend() -> None:
    """SVG draws only incident findings (IPC, mutex, starvation) and excludes system noise."""
    snapshot = load_snapshot(INCIDENT_DIR)
    findings = run_all(snapshot)
    svg = render_wait_for_svg(snapshot, findings)
    assert "IPC Deadlock" in svg
    assert "Mutex Deadlock" in svg
    assert "CPU Starvation" in svg
    assert "mutex_demo:config_writer" in svg
    assert "mutex_demo:stats_reporter" in svg
    assert "stats_lock" in svg
    assert "cfg_lock" in svg
    assert "MsgSend -&gt; (SEND)" in svg
    assert "Deadlock / Inversion" in svg
    for noise in ("procnto-smp-instr", "devc-ser8250", "ksh", "hangwatchd", "pidin"):
        assert noise not in svg


def test_html_report_hero_graph_first_and_verdict() -> None:
    """HTML report places exact verdict and inline SVG wait-for graph above findings."""
    inc_snap = load_snapshot(INCIDENT_DIR)
    inc_findings = run_all(inc_snap)
    assert (
        build_verdict(inc_findings) == "2 deadlocks (1 IPC, 1 mutex) and 1 starved control thread."
    )

    snapshot = load_snapshot(DEMO_DIR)
    findings = run_all(snapshot)
    verdict = build_verdict(findings)
    assert verdict == "1 deadlock (1 IPC) and 1 starved control thread."

    html = render_html_report(snapshot, findings, options=ReportOptions(mode="offline"))
    assert "Hangwatch Report" in html
    assert "<svg" in html
    assert "DEADLOCK" in html
    assert html.index("<svg") < html.index("<h2>Findings")
    assert verdict in html
    for finding in findings:
        if finding.severity != "low":
            assert escape(finding.title) in html
    assert "QNX 8.0.0" in html


def test_no_aps_mentions_in_findings() -> None:
    """No finding explanation or fix may reference discontinued QNX APS."""
    snapshot = load_snapshot(DEMO_DIR)
    for finding in run_all(snapshot):
        combined = f"{finding.title} {finding.explanation} {finding.fix}".lower()
        assert "adaptive partitioning" not in combined
        assert " aps" not in combined
        assert "(aps)" not in combined


def test_empty_snapshot_reports() -> None:
    """Empty snapshot renders cleanly in both text and HTML/SVG reports."""
    snapshot = Snapshot(source="empty")
    svg = render_wait_for_svg(snapshot)
    assert "No active deadlock" in svg
    opts = ReportOptions(mode="offline", ai_explanation="Summary text")
    html = render_html_report(snapshot, [], options=opts)
    assert "No diagnostic issues detected" in html
    assert "No hangs, deadlocks, or thread starvation detected." in html
    assert "Summary text" in html

    buf = StringIO()
    console = Console(file=buf, force_terminal=False)
    render_text_report(snapshot, [], options=opts, console=console)
    output = buf.getvalue()
    assert "No diagnostic issues detected" in output
    assert "Summary text" in output


def test_cli_analyze_demo_live_and_outputs(tmp_path: Path) -> None:
    """CLI analyze on demo_live exits 2, uses basenames, and writes HTML + JSON reports."""
    runner = CliRunner()
    html_path = tmp_path / "demo.html"
    json_path = tmp_path / "demo.json"
    result = runner.invoke(
        app,
        [
            "analyze",
            str(DEMO_DIR),
            "--binary",
            str(DEMO_DIR / "bin" / "hog_demo"),
            "--binary",
            str(DEMO_DIR / "bin" / "deadlock_demo"),
            "--html",
            str(html_path),
            "--json",
            str(json_path),
            "--offline",
        ],
    )
    assert result.exit_code == CRITICAL_EXIT
    assert html_path.is_file()
    assert "<svg" in html_path.read_text(encoding="utf-8")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["release"] == "8.0.0"
    deadlock = next(f for f in payload["findings"] if f["rule_id"] == "deadlock")
    assert "deadlock_demo(1019906) <-> deadlock_demo(1019918)" in deadlock["title"]


def test_cli_analyze_healthy_and_all_flag() -> None:
    """CLI analyze on healthy sample exits 0; --all includes low-severity notes."""
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", str(HEALTHY_DIR), "--offline"])
    assert result.exit_code == 0
    result_all = runner.invoke(app, ["analyze", str(HEALTHY_DIR), "--offline", "--all"])
    assert result_all.exit_code == 0


def test_cli_analyze_missing_folder_exits_one(tmp_path: Path) -> None:
    """CLI analyze on missing folder exits 1 with an error message."""
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", str(tmp_path / "does_not_exist"), "--offline"])
    assert result.exit_code == 1


def test_posix_paths_and_no_mtime_capture_time(tmp_path: Path) -> None:
    """Paths use forward slashes and capture_time is 'unknown' without slog2/daemon JSON."""
    (tmp_path / "pidin.txt").write_text(
        (HEALTHY_DIR / "pidin.txt").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    snap = load_snapshot(tmp_path)
    assert "\\" not in snap.source
    assert snap.capture_time == "unknown"
    html = render_html_report(snap, [], options=ReportOptions(mode="offline"))
    assert "unknown" in html
    assert "pidin only" in html
    assert "\\" not in html


def test_daemon_evidence_in_incident_bugs_report() -> None:
    """incident_bugs HTML report shows hangwatchd confirmation, mutex sync addr, and blocked_ms."""
    snap = load_snapshot(INCIDENT_DIR)
    findings = run_all(snap)
    html = render_html_report(snap, findings, options=ReportOptions(mode="offline"))
    assert "hangwatchd (on-target) + pidin" in html
    min_daemon_notes = 2  # one IPC card and one mutex card
    notes = re.findall(r"Confirmed on target by hangwatchd: seen in \d+ consecutive", html)
    assert len(notes) >= min_daemon_notes
    frames = [json.loads(p.read_text()) for p in sorted(INCIDENT_DIR.glob("hangwatch_*.json"))]
    sync = next(t["sync"] for t in frames[-1]["threads"] if t["state"] == "MUTEX")
    assert sync in html
    assert re.search(r"blocked for \d+ s", html)


def test_terminal_table_readable_at_100_columns() -> None:
    """With COLUMNS=100, findings titles stay readable and do not collapse to 1-char widths."""
    snap = load_snapshot(INCIDENT_DIR)
    findings = run_all(snap)
    buf = StringIO()
    console = Console(file=buf, force_terminal=False, width=100)
    render_text_report(snap, findings, options=ReportOptions(mode="offline"), console=console)
    output = buf.getvalue()
    assert "IPC deadlock cycle:" in output
    assert "Mutex deadlock:" in output
    assert "Thread starvation:" in output


def test_cli_version_help_and_html_polish() -> None:
    """CLI supports --version and analyze --help examples; HTML has print/theme/favicon."""
    runner = CliRunner()
    ver = runner.invoke(app, ["--version"])
    assert ver.exit_code == 0
    assert "hangwatch " in ver.stdout

    hlp = runner.invoke(app, ["analyze", "--help"])
    assert hlp.exit_code == 0
    assert "Examples:" in hlp.stdout
    assert "names the mutex" in hlp.stdout

    snap = load_snapshot(INCIDENT_DIR)
    html = render_html_report(snap, run_all(snap))
    assert 'name="description"' in html
    assert 'rel="icon"' in html
    assert "@media print" in html
    assert "prefers-color-scheme: light" in html
