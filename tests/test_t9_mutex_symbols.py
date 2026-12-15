"""Tests for T9: resolving mutex deadlock symbol names from ELF binaries."""

from __future__ import annotations

import shutil
from pathlib import Path

from hangwatch.collect import load_snapshot
from hangwatch.model import RuleConfig
from hangwatch.parsers.elf import _symbol_at_stdlib, symbol_at
from hangwatch.report.html import render_html_report
from hangwatch.report.svg import render_wait_for_svg
from hangwatch.rules import run_all

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
MUTEX_BIN = SAMPLES / "incident_bugs" / "bin" / "mutex_demo"


def test_symbol_at_resolves_real_mutex_demo_locks() -> None:
    """Both pyelftools and the stdlib ELF64 fallback resolve stats_lock and cfg_lock."""
    assert symbol_at(MUTEX_BIN, 0x2008) == "stats_lock"
    assert symbol_at(MUTEX_BIN, 0x2010) == "cfg_lock"
    assert _symbol_at_stdlib(MUTEX_BIN, 0x2008) == "stats_lock"
    assert _symbol_at_stdlib(MUTEX_BIN, 0x2010) == "cfg_lock"
    assert symbol_at(MUTEX_BIN, 0x999999) is None


def test_incident_bugs_auto_names_mutexes_and_svg_and_html() -> None:
    """Auto-discovered bin/mutex_demo names both locks in findings, fix text, SVG, and HTML."""
    snap = load_snapshot(SAMPLES / "incident_bugs")
    findings = run_all(snap, RuleConfig())
    mutex = next(f for f in findings if f.rule_id == "mutex_deadlock")

    combined = "\n".join([*mutex.evidence, mutex.explanation, mutex.fix])
    assert (
        "config_writer waits for stats_lock (mutex_demo+0x2008), held by stats_reporter" in combined
    )
    assert (
        "stats_reporter waits for cfg_lock (mutex_demo+0x2010), held by config_writer" in combined
    )
    assert "take cfg_lock before stats_lock in both threads" in mutex.fix

    svg = render_wait_for_svg(snap, findings)
    assert "stats_lock" in svg
    assert "cfg_lock" in svg

    html = render_html_report(snap, findings)
    assert "names the mutex" in html
    assert "stats_lock" in html


def test_mutex_without_binary_falls_back_to_offset_and_explicit_flag_resolves(
    tmp_path: Path,
) -> None:
    """Without bin/, reports mutex_demo+0x2008; passing --binary resolves stats_lock."""
    for item in (SAMPLES / "incident_bugs").iterdir():
        if item.is_file():
            shutil.copy2(item, tmp_path / item.name)

    snap_no_bin = load_snapshot(tmp_path)
    findings_no_bin = run_all(snap_no_bin, RuleConfig())
    mutex_no_bin = next(f for f in findings_no_bin if f.rule_id == "mutex_deadlock")
    assert "mutex_demo+0x2008" in "\n".join(mutex_no_bin.evidence)
    assert "stats_lock" not in "\n".join(mutex_no_bin.evidence)
    assert "mutex_demo+0x2008" in render_wait_for_svg(snap_no_bin, findings_no_bin)

    snap_with_bin = load_snapshot(tmp_path)
    findings_with_bin = run_all(snap_with_bin, RuleConfig(binaries=[MUTEX_BIN]))
    mutex_with_bin = next(f for f in findings_with_bin if f.rule_id == "mutex_deadlock")
    assert "stats_lock" in "\n".join(mutex_with_bin.evidence)
    assert "take cfg_lock before stats_lock in both threads" in mutex_with_bin.fix
