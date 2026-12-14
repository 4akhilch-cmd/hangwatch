"""Tests for buildfile library dependency and permission validation rules."""

from __future__ import annotations

from pathlib import Path

from hangwatch.model import RuleConfig, Snapshot
from hangwatch.parsers.buildfile import parse_buildfile
from hangwatch.rules.buildfile import check_buildfiles

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
BROKEN_IFS = ROOT / "tests" / "fixtures" / "broken_ifs.build"


def test_real_buildfiles_pass_with_demo_binaries() -> None:
    """Real ifs.build + system.build satisfy all DT_NEEDED libs and bin/ perms."""
    entries = parse_buildfile((DEMO_DIR / "ifs.build").read_text(encoding="utf-8"), "ifs.build")
    entries.extend(
        parse_buildfile((DEMO_DIR / "system.build").read_text(encoding="utf-8"), "system.build")
    )
    snapshot = Snapshot(source=str(DEMO_DIR), build_entries=entries)
    config = RuleConfig(
        binaries=[DEMO_DIR / "bin" / "hog_demo", DEMO_DIR / "bin" / "deadlock_demo"]
    )
    assert check_buildfiles(snapshot, config) == []


def test_broken_ifs_reports_missing_libslog2() -> None:
    """broken_ifs.build (without libslog2) must report libslog2.so.1 missing."""
    entries = parse_buildfile(BROKEN_IFS.read_text(encoding="utf-8"), "broken_ifs.build")
    entries.extend(
        parse_buildfile((DEMO_DIR / "system.build").read_text(encoding="utf-8"), "system.build")
    )
    snapshot = Snapshot(source="broken_ifs", build_entries=entries)
    config = RuleConfig(binaries=[DEMO_DIR / "bin" / "hog_demo"])
    findings = check_buildfiles(snapshot, config)
    missing = [f for f in findings if f.rule_id == "buildfile_missing_lib"]
    assert len(missing) == 1
    assert missing[0].severity == "high"
    assert "libslog2.so.1" in missing[0].title


def test_bin_entry_without_exec_perms_flagged() -> None:
    """A bin/ file entry with missing or non-executable perms must be flagged."""
    text = (
        "[uid=0 gid=0 perms=0644]\n"
        "bin/sensor_app=local/sensor_app\n"
        "[perms=0755] bin/ok_app=local/ok_app\n"
        "[type=link] bin/alias_app=ok_app\n"
    )
    entries = parse_buildfile(text, "custom.build")
    snapshot = Snapshot(source="custom", build_entries=entries)
    findings = check_buildfiles(snapshot, RuleConfig())
    assert len(findings) == 1
    assert findings[0].rule_id == "buildfile_perms"
    assert findings[0].severity == "high"
    assert "bin/sensor_app" in findings[0].title
