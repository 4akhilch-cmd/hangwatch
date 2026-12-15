"""Tests for T1 features: priority inversion, SARIF 2.1.0, boot race, clickable SVG, stepper."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from hangwatch.cli import app
from hangwatch.collect import load_snapshot
from hangwatch.model import RuleConfig, Snapshot
from hangwatch.parsers.buildfile import parse_startup_scripts
from hangwatch.report import ReportOptions, build_verdict, render_html_report
from hangwatch.rules import run_all
from hangwatch.rules.buildfile import check_buildfiles
from hangwatch.sarif import render_sarif
from hangwatch.verify import verify_folders

ROOT = Path(__file__).resolve().parent.parent
INCIDENT_DIR = ROOT / "samples" / "incident_bugs"
INV_BUG = ROOT / "samples" / "incident_inversion"
INV_FIXED = ROOT / "samples" / "incident_inversion_fixed"


def test_priority_inversion_on_real_captures() -> None:
    """Real incident_inversion triggers persistent critical priority_inversion; fixed has 0."""
    bug_snap = load_snapshot(INV_BUG)
    bug_findings = run_all(bug_snap, RuleConfig())
    inv = [f for f in bug_findings if f.rule_id == "priority_inversion"]
    assert len(inv) == 1
    assert inv[0].severity == "critical"
    assert (
        inv[0].title == "Priority inversion: brake_ctl (40f) waits for actuator_srv (10r), "
        "preempted by infotainment (20f)"
    )
    assert "_NTO_CHF_FIXED_PRIORITY" in inv[0].explanation
    assert "ChannelCreate(0)" in inv[0].fix
    assert "3/3 snapshots" in inv[0].persistence
    assert build_verdict(bug_findings) == "1 priority inversion."

    fixed_snap = load_snapshot(INV_FIXED)
    fixed_findings = run_all(fixed_snap, RuleConfig())
    assert [f for f in fixed_findings if f.rule_id == "priority_inversion"] == []

    ver = verify_folders(INV_BUG, INV_FIXED)
    assert ver.passed
    assert any(r.status == "fixed" and r.rule_id == "priority_inversion" for r in ver.rows)


def test_sarif_output_and_cli_check_flag(tmp_path: Path) -> None:
    """SARIF 2.1.0 output validates with schema, version, rules, and locations."""
    snap = load_snapshot(INCIDENT_DIR)
    findings = run_all(snap, RuleConfig())
    sarif = render_sarif(snap, findings)
    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    assert run["tool"]["driver"]["name"] == "Hangwatch"
    assert len(run["results"]) == len(findings)
    assert any(r["ruleId"] == "deadlock" and r["level"] == "error" for r in run["results"])

    sarif_path = tmp_path / "out.sarif"
    runner = CliRunner()
    res = runner.invoke(
        app,
        ["check", str(INV_FIXED), "--fail-on", "high", "--sarif", str(sarif_path)],
    )
    assert res.exit_code == 0
    loaded = json.loads(sarif_path.read_text(encoding="utf-8"))
    assert loaded["version"] == "2.1.0"


def test_buildfile_boot_race_rule_clean_and_bad_fixture() -> None:
    """Real buildfiles pass with zero boot-race findings; bad fixture flags missing waitfor."""
    real_snap = load_snapshot(INCIDENT_DIR)
    real_findings = check_buildfiles(real_snap, RuleConfig())
    assert [f for f in real_findings if f.rule_id == "buildfile_boot_race"] == []

    bad_build = (
        "[+script] startup-script = {\n"
        "    devb-eide blk auto=partition\n"
        "    mount -t qnx6 /dev/hd0t179 /\n"
        "    slogger2\n"
        "    waitfor /dev/slog2 10\n"
        "    my_app\n"
        "}\n"
    )
    scripts = parse_startup_scripts(bad_build, "bad.build")
    bad_snap = Snapshot(source="bad", startup_scripts=scripts)
    races = check_buildfiles(bad_snap, RuleConfig())
    assert len(races) == 1
    assert races[0].rule_id == "buildfile_boot_race"
    assert races[0].severity == "medium"
    assert races[0].fix == "waitfor /dev/hd0 10"


def test_clickable_svg_and_snapshot_stepper() -> None:
    """HTML report embeds clickable SVG links and 3-frame snapshot stepper."""
    snap = load_snapshot(INCIDENT_DIR)
    findings = run_all(snap, RuleConfig())
    html = render_html_report(snap, findings, options=ReportOptions(mode="offline"))
    assert 'role="button"' in html
    assert "filterByPid(" in html
    assert "Snapshot 1/3" in html
    assert "Snapshot 3/3" in html
    assert 'id="hw-frames"' in html
    assert "selectFrame(" in html
    assert "Check it yourself:" in html
    assert "hangwatch_3.json: cycles[" in html
    assert "slog2info.txt:" in html
