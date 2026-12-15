"""Orphaned mutex rule on the real QNX 8.0 capture, with and without hangwatchd."""

from __future__ import annotations

import shutil
from pathlib import Path

from hangwatch.collect import load_snapshot
from hangwatch.parsers.pidin import parse_pidin
from hangwatch.report.svg import render_wait_for_svg
from hangwatch.rules import run_all
from hangwatch.verify import verify_folders

LOADER_TID = 3  # calib_loader, which exited holding calib_lock
SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def _orphans(folder: Path) -> list[str]:
    return [f.title for f in run_all(load_snapshot(folder)) if f.rule_id == "orphaned_mutex"]


def test_orphaned_mutex_found_and_named() -> None:
    titles = _orphans(SAMPLES / "incident_orphan")
    assert len(titles) == 1
    assert "control_loop" in titles[0]
    assert "calib_lock" in titles[0]
    assert "owner tid 3 exited" in titles[0]


def test_orphaned_mutex_fixed_build_is_clean() -> None:
    assert _orphans(SAMPLES / "incident_orphan_fixed") == []


def test_orphaned_mutex_from_pidin_alone(tmp_path: Path) -> None:
    """Without the daemon, the owner comes from pidin's Blocked column."""
    for src in (SAMPLES / "incident_orphan").glob("pidin_*.txt"):
        shutil.copy(src, tmp_path / src.name)
    titles = _orphans(tmp_path)
    assert len(titles) == 1
    assert "owner tid 3 exited" in titles[0]


def test_pidin_mutex_owner_parsed() -> None:
    text = (SAMPLES / "incident_orphan" / "pidin_1.txt").read_text()
    row = next(t for t in parse_pidin(text) if t.state == "MUTEX")
    assert row.mutex_owner_tid == LOADER_TID
    assert row.blocked_int == row.pid
    assert row.sync_addr.startswith("0x")


def test_orphaned_mutex_svg_panel_and_verify() -> None:
    """Real incident_orphan renders an Orphaned Mutex SVG panel and verifies against fixed."""
    snap = load_snapshot(SAMPLES / "incident_orphan")
    findings = run_all(snap)
    svg = render_wait_for_svg(snap, findings)
    assert "Orphaned Mutex" in svg
    assert "calib_lock" in svg
    assert "EXITED OWNER" in svg

    result = verify_folders(SAMPLES / "incident_orphan", SAMPLES / "incident_orphan_fixed")
    assert result.passed
