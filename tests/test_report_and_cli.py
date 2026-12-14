"""Tests for terminal report, HTML/SVG report, and Typer CLI."""

from __future__ import annotations

import json
from html import escape
from io import StringIO
from pathlib import Path

from rich.console import Console
from typer.testing import CliRunner

from qnx_lens.cli import app
from qnx_lens.collect import load_snapshot
from qnx_lens.model import Snapshot
from qnx_lens.report import render_html_report, render_text_report
from qnx_lens.report.svg import render_wait_for_svg
from qnx_lens.rules import run_all

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"

CRITICAL_EXIT = 2


def test_html_report_contains_svg_and_findings() -> None:
    """HTML report includes inline SVG wait-for graph and all finding titles."""
    snapshot = load_snapshot(DEMO_DIR)
    findings = run_all(snapshot)
    html = render_html_report(snapshot, findings, mode="offline")
    assert "<svg" in html
    assert "IPC Process Wait-For Graph" in html
    assert "DEADLOCK" in html
    for finding in findings:
        assert escape(finding.title) in html
    assert "QNX 8.0.0" in html


def test_empty_snapshot_reports() -> None:
    """Empty snapshot renders cleanly in both text and HTML/SVG reports."""
    snapshot = Snapshot(source="empty")
    svg = render_wait_for_svg(snapshot)
    assert "No active SEND/REPLY" in svg
    html = render_html_report(snapshot, [], mode="offline", ai_explanation="Summary text")
    assert "No diagnostic issues detected" in html
    assert "Summary text" in html

    buf = StringIO()
    console = Console(file=buf, force_terminal=False)
    render_text_report(snapshot, [], mode="offline", ai_explanation="Summary", console=console)
    output = buf.getvalue()
    assert "No diagnostic issues detected" in output
    assert "Summary" in output


def test_cli_analyze_demo_live_and_outputs(tmp_path: Path) -> None:
    """CLI analyze on demo_live exits 2 and writes HTML + JSON reports."""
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
    assert any(f["rule_id"] == "deadlock" for f in payload["findings"])


def test_cli_analyze_healthy_exits_zero() -> None:
    """CLI analyze on healthy sample exits 0."""
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", str(HEALTHY_DIR), "--offline"])
    assert result.exit_code == 0


def test_cli_analyze_missing_folder_exits_one(tmp_path: Path) -> None:
    """CLI analyze on missing folder exits 1 with an error message."""
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", str(tmp_path / "does_not_exist"), "--offline"])
    assert result.exit_code == 1
