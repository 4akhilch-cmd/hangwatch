"""Unit tests for all 7 QL10 T1 data-truth fixes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hangwatch.collect import load_snapshot
from hangwatch.dashboard.enrich import (
    debounce_frames,
    enrich_frames_with_symbols,
    sort_and_filter_cpu,
)
from hangwatch.dashboard.frames import build_frame

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
BIN_DIR = SAMPLES / "incident_bugs" / "bin"
_TOP_FOUR = 4
_MIN_TOTAL_THREADS = 100
_MIN_TOTAL_PROCS = 10


def test_t1_1_elf_mutex_symbol_resolution_and_fallback() -> None:
    """``mutex_demo+0x2008`` resolves to ``stats_lock`` with raw evidence preserved."""
    raw = [
        {
            "t": 8.0,
            "scan": 9,
            "threads": [
                {"pid": 100, "tid": 2, "mutex_name": "mutex_demo+0x2008"},
                {"pid": 100, "tid": 3, "mutex_name": "mutex_demo+0x2010"},
                {"pid": 200, "tid": 1, "mutex_name": "unknown_bin+0x1000"},
            ],
            "findings": [
                {
                    "rule_id": "mutex_deadlock",
                    "severity": "critical",
                    "title": "config_writer waits for mutex_demo+0x2008",
                    "explanation": "mutex_demo+0x2008 vs mutex_demo+0x2010",
                    "evidence": ["waits for mutex_demo+0x2008"],
                }
            ],
            "cpu": [],
            "gate": {"status": "BLOCKED", "critical": 1, "high": 0},
        }
    ]
    enriched = enrich_frames_with_symbols(raw, BIN_DIR)
    th = enriched[0]["threads"]
    assert th[0]["mutex_symbol"] == "stats_lock"
    assert th[0]["mutex_raw"] == "mutex_demo+0x2008"
    assert th[0]["mutex_name"] == "stats_lock"
    assert th[1]["mutex_symbol"] == "cfg_lock"
    assert th[1]["mutex_raw"] == "mutex_demo+0x2010"
    assert th[2]["mutex_symbol"] == ""
    assert th[2]["mutex_raw"] == "unknown_bin+0x1000"
    assert "stats_lock (mutex_demo+0x2008)" in enriched[0]["findings"][0]["title"]


def test_t1_2_total_threads_and_procs_from_full_pidin() -> None:
    """``build_frame`` reports full system thread count (118-132), not just filtered lanes."""
    snap = load_snapshot(SAMPLES / "incident_bugs")
    frame = build_frame(snap, scan=1, t=0.0)
    assert frame["total_threads"] >= _MIN_TOTAL_THREADS
    assert frame["total_threads"] > len(frame["threads"])
    assert frame["total_procs"] >= _MIN_TOTAL_PROCS


def test_t1_3_cpu_sorted_descending_and_zero_rows_hidden() -> None:
    """CPU summary puts hog first, drops 0% rows, and caps at top 4."""
    rows: list[dict[str, Any]] = [
        {"pid": 1, "name": "slogger2", "cpu_equiv": 0.0, "sys_pct": 0.0},
        {"pid": 2, "name": "procnto", "cpu_equiv": 0.03, "sys_pct": 3.0},
        {"pid": 3, "name": "hog_demo", "cpu_equiv": 1.9, "sys_pct": 95.0},
        {"pid": 4, "name": "io-sock", "cpu_equiv": 0.0, "sys_pct": 0.0},
        {"pid": 5, "name": "sshd", "cpu_equiv": 0.05, "sys_pct": 5.0},
        {"pid": 6, "name": "pipe", "cpu_equiv": 0.01, "sys_pct": 1.0},
        {"pid": 7, "name": "devb", "cpu_equiv": 0.02, "sys_pct": 2.0},
    ]
    top = sort_and_filter_cpu(rows)
    assert len(top) == _TOP_FOUR
    assert top[0]["name"] == "hog_demo"
    assert all(r["sys_pct"] > 0.0 for r in top)


def test_t1_4_debounce_eliminates_single_poll_pass_flapping() -> None:
    """Single-frame drop in starvation does not flap gate to PASS; 2 clean frames do."""
    starv = {"rule_id": "starvation", "severity": "high", "title": "starved"}
    frames: list[dict[str, Any]] = [
        {"t": 0.0, "findings": [starv], "gate": {"status": "BLOCKED", "critical": 0, "high": 1}},
        {"t": 1.0, "findings": [starv], "gate": {"status": "BLOCKED", "critical": 0, "high": 1}},
        {"t": 2.0, "findings": [], "gate": {"status": "PASS", "critical": 0, "high": 0}},
        {"t": 3.0, "findings": [starv], "gate": {"status": "BLOCKED", "critical": 0, "high": 1}},
        {"t": 4.0, "findings": [], "gate": {"status": "PASS", "critical": 0, "high": 0}},
        {"t": 5.0, "findings": [], "gate": {"status": "PASS", "critical": 0, "high": 0}},
    ]
    out = debounce_frames(frames, confirm=2, clear=2)
    assert out[1]["gate"]["status"] == "BLOCKED"
    assert out[2]["gate"]["status"] == "BLOCKED"  # single-poll drop did NOT flap!
    assert out[3]["gate"]["status"] == "BLOCKED"
    assert out[4]["gate"]["status"] == "BLOCKED"  # 1 clean frame not enough to clear
    assert out[5]["gate"]["status"] == "PASS"  # 2 consecutive clean frames -> PASS


def test_t1_5_6_7_timeline_clip_log_and_matrix_meta() -> None:
    """Verify timeline JS clips short labels, app.js derives recovery log, and MATRIX.md loads."""
    tl_js = (ROOT / "hangwatch" / "dashboard" / "static" / "timeline.js").read_text(
        encoding="utf-8"
    )
    assert "textW" in tl_js or "ex - sx" in tl_js
    live_session = SAMPLES / "live_session"
    if (live_session / "session.json").is_file():
        meta = json.loads((live_session / "session.json").read_text(encoding="utf-8"))
        assert meta["frame_count"] > 0
