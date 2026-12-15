"""Tests for T1: ``hangwatch lint`` static C hang predictor, SARIF, and predict->catch->prove."""

from __future__ import annotations

import json
import re
from pathlib import Path

from typer.testing import CliRunner

from hangwatch.cli import app
from hangwatch.lint import lint_files, lint_source, render_chain_lines, render_lint_sarif

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "target" / "src"
SAMPLES = ROOT / "samples"
CODELAB = ROOT / "docs" / "codelab" / "debug-hung-qnx-procfs.md"
_MUTEX_LINE = 67
_ORPHAN_LINE = 54
_DEADLOCK_LINE = 133
_INVERSION_LINE = 147
_EXPECTED_BUG_FINDINGS = 4
_ERROR_EXIT_CODE = 2


def test_lint_real_demo_bug_builds() -> None:
    """Bug builds of all 5 real demos produce exact expected findings (and 0 for hog_demo)."""
    mutex_f = lint_files([SRC_DIR / "mutex_demo.c"])
    assert [f.rule_id for f in mutex_f] == ["HW-L001"]
    assert "cfg_lock" in mutex_f[0].message and "stats_lock" in mutex_f[0].message
    assert mutex_f[0].line == _MUTEX_LINE

    orphan_f = lint_files([SRC_DIR / "orphan_demo.c"])
    assert [f.rule_id for f in orphan_f] == ["HW-L002"]
    assert orphan_f[0].line == _ORPHAN_LINE
    assert "calib_lock" in orphan_f[0].message

    deadlock_f = lint_files([SRC_DIR / "deadlock_demo.c"])
    assert [f.rule_id for f in deadlock_f] == ["HW-L003"]
    assert deadlock_f[0].line == _DEADLOCK_LINE

    inv_f = lint_files([SRC_DIR / "inversion_demo.c"])
    assert [f.rule_id for f in inv_f] == ["HW-L004"]
    assert inv_f[0].line == _INVERSION_LINE

    assert lint_files([SRC_DIR / "hog_demo.c"]) == []


def test_lint_real_demo_fixed_builds_are_clean() -> None:
    """All 5 real demos with -DHANGWATCH_FIXED produce zero lint findings."""
    assert lint_files([SRC_DIR], defines=["HANGWATCH_FIXED"]) == []


def test_lint_codelab_abba_snippet_reports_l001() -> None:
    """Extracting the real abba.c code block from the codelab triggers HW-L001."""
    md = CODELAB.read_text(encoding="utf-8")
    blocks = re.findall(r"```c\r?\n([\s\S]*?)```", md)
    abba = next(b for b in blocks if "takes_A_then_B" in b)
    findings = lint_source("abba.c", abba)
    assert any(f.rule_id == "HW-L001" and "A" in f.symbols and "B" in f.symbols for f in findings)


def test_lint_sarif_and_predict_catch_prove_chain_and_cli(tmp_path: Path) -> None:
    """SARIF carries exact physicalLocation, chain links predict->catch->prove, CLI exits 2/0."""
    findings = lint_files([SRC_DIR])
    sarif = render_lint_sarif(findings)
    assert sarif["version"] == "2.1.0"
    results = sarif["runs"][0]["results"]
    assert len(results) == _EXPECTED_BUG_FINDINGS
    first_loc = results[0]["locations"][0]["physicalLocation"]
    assert first_loc["region"]["startLine"] > 0

    chains = render_chain_lines(findings, SAMPLES / "incident_bugs", SAMPLES / "incident_fixed")
    assert any(
        "PREDICTED by lint at mutex_demo.c:67" in c and "FIXED (verify)" in c for c in chains
    )
    assert any("PREDICTED by lint at deadlock_demo.c:133" in c for c in chains)

    orphan_chains = render_chain_lines(
        findings, SAMPLES / "incident_orphan", SAMPLES / "incident_orphan_fixed"
    )
    assert any(
        "PREDICTED by lint at orphan_demo.c:54" in c and "FIXED (verify)" in c
        for c in orphan_chains
    )

    runner = CliRunner()
    sarif_path = tmp_path / "lint.sarif"
    json_path = tmp_path / "lint.json"
    res_bug = runner.invoke(
        app,
        [
            "lint",
            str(SRC_DIR),
            "--sarif",
            str(sarif_path),
            "--json",
            str(json_path),
            "--capture",
            str(SAMPLES / "incident_bugs"),
            "--fixed",
            str(SAMPLES / "incident_fixed"),
        ],
    )
    assert res_bug.exit_code == _ERROR_EXIT_CODE
    assert "PREDICTED by lint" in res_bug.stdout
    assert json.loads(sarif_path.read_text(encoding="utf-8"))["version"] == "2.1.0"
    assert (
        len(json.loads(json_path.read_text(encoding="utf-8"))["findings"]) == _EXPECTED_BUG_FINDINGS
    )

    res_fix = runner.invoke(app, ["lint", str(SRC_DIR), "--define", "HANGWATCH_FIXED"])
    assert res_fix.exit_code == 0
    assert "0 findings" in res_fix.stdout
