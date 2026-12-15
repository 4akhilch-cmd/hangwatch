"""Tests for ``hangwatch verify`` before/after diffing and ``hangwatch check`` CI gate."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from hangwatch.cli import app
from hangwatch.verify import render_verify_html, verify_folders

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"
FAIL_EXIT = 2


def test_verify_demo_to_healthy_passes_and_writes_html(tmp_path: Path) -> None:
    """Verifying demo_live -> healthy passes and produces green FIXED badges."""
    result = verify_folders(DEMO_DIR, HEALTHY_DIR)
    assert result.passed
    assert any(r.status == "fixed" and r.rule_id == "deadlock" for r in result.rows)
    assert any(r.status == "fixed" and r.rule_id == "starvation" for r in result.rows)

    html = render_verify_html(result)
    assert "PASS:" in html
    assert "FIXED" in html

    runner = CliRunner()
    html_out = tmp_path / "verify.html"
    cli_res = runner.invoke(
        app,
        ["verify", str(DEMO_DIR), str(HEALTHY_DIR), "--html", str(html_out)],
    )
    assert cli_res.exit_code == 0
    assert html_out.is_file()


def test_verify_unfixed_or_regression_fails() -> None:
    """Unresolved critical/high findings or new high+ regressions exit 2."""
    runner = CliRunner()
    still_broken = runner.invoke(app, ["verify", str(DEMO_DIR), str(DEMO_DIR)])
    assert still_broken.exit_code == FAIL_EXIT

    regression = runner.invoke(app, ["verify", str(HEALTHY_DIR), str(DEMO_DIR)])
    assert regression.exit_code == FAIL_EXIT


def test_check_ci_gate_thresholds(tmp_path: Path) -> None:
    """``hangwatch check`` enforces --fail-on thresholds, writes Markdown, and rejects bogus."""
    runner = CliRunner()
    md_path = tmp_path / "summary.md"
    res_crit = runner.invoke(
        app,
        ["check", str(DEMO_DIR), "--fail-on", "critical", "--markdown", str(md_path)],
    )
    assert res_crit.exit_code == FAIL_EXIT
    md_text = md_path.read_text(encoding="utf-8")
    assert "RELEASE GATE: BLOCKED" in md_text
    assert "Top recommended fix:" in md_text

    assert runner.invoke(app, ["check", str(DEMO_DIR), "--fail-on", "high"]).exit_code == FAIL_EXIT
    md_ok = tmp_path / "ok.md"
    res_ok = runner.invoke(
        app,
        ["check", str(HEALTHY_DIR), "--fail-on", "medium", "--markdown", str(md_ok)],
    )
    assert res_ok.exit_code == 0
    assert "RELEASE GATE: PASS" in md_ok.read_text(encoding="utf-8")
    assert runner.invoke(app, ["check", str(HEALTHY_DIR), "--fail-on", "bogus"]).exit_code == 1
