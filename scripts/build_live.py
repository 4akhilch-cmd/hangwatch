"""Build static Pages replay bundle (``docs/live.html``, ``docs/live/``, ``docs/assets/``)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from hangwatch.dashboard.frames import frames_from_capture

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "hangwatch" / "dashboard" / "static"
THEME_CSS = ROOT / "hangwatch" / "report" / "theme.css"
LIVE_DIR = ROOT / "docs" / "live"
ASSETS_DIR = ROOT / "docs" / "assets"

_CAPTIONS: list[dict[str, Any]] = [
    {"t": 0.0, "text": "T+00 s — QNX 8.0 target healthy. hangwatchd scanning /proc every 1 s."},
    {
        "t": 8.0,
        "text": (
            "T+08 s — Mutex deadlock formed (config_writer <-> stats_reporter); confirmed in 2.5 s."
        ),
    },
    {
        "t": 10.0,
        "text": "T+10 s — IPC MsgSend cycle caught live between two deadlock_demo processes.",
    },
    {"t": 12.0, "text": "T+12 s — Deadlocks cleared; release gate returns to PASS."},
    {
        "t": 14.0,
        "text": "T+14 s — SCHED_FIFO prio 60 CPU hog starves prio 10 sensor_loop; gate BLOCKED.",
    },
]


def _copy_frames(frames_dir: Path) -> None:
    """Copy ``samples/live_session`` if present, else build a 6-frame bugs->fixed replay."""
    live_src = ROOT / "samples" / "live_session"
    if (live_src / "session.json").is_file() and (live_src / "frames").is_dir():
        shutil.copy2(live_src / "session.json", LIVE_DIR / "session.json")
        for item in sorted((live_src / "frames").glob("*.json")):
            shutil.copy2(item, frames_dir / item.name)
        return
    bugs_frames = frames_from_capture(
        ROOT / "samples" / "incident_bugs", start_scan=1, t_offset=0.0
    )
    fixed_frames = frames_from_capture(
        ROOT / "samples" / "incident_fixed",
        start_scan=len(bugs_frames) + 1,
        t_offset=len(bugs_frames) * 2.0,
    )
    all_frames: list[dict[str, Any]] = [*bugs_frames, *fixed_frames]
    for idx, frame in enumerate(all_frames, start=1):
        (frames_dir / f"{idx:04d}.json").write_text(json.dumps(frame, indent=2), encoding="utf-8")
    meta = {
        "target": all_frames[0]["target"] if all_frames else "QNX 8.0.0 x86_64",
        "interval_s": 2.0,
        "frame_count": len(all_frames),
        "source": "samples/incident_bugs -> samples/incident_fixed",
    }
    (LIVE_DIR / "session.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _write_compare_bundle() -> None:
    """Write ``docs/live/compare/compare.json`` for the ``?compare=1`` Bug|Fixed split view."""
    compare_dir = LIVE_DIR / "compare"
    compare_dir.mkdir(parents=True, exist_ok=True)
    bug_frames = frames_from_capture(ROOT / "samples" / "incident_bugs", start_scan=1, t_offset=0.0)
    fixed_frames = frames_from_capture(
        ROOT / "samples" / "incident_fixed", start_scan=1, t_offset=0.0
    )
    payload = {"bug": bug_frames, "fixed": fixed_frames}
    (compare_dir / "compare.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def build_live_bundle() -> Path:
    """Build ``docs/live.html``, ``docs/live/*``, and ``docs/assets/hw.css``."""
    frames_dir = LIVE_DIR / "frames"
    if LIVE_DIR.exists():
        shutil.rmtree(LIVE_DIR)
    frames_dir.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    shutil.copy2(THEME_CSS, ASSETS_DIR / "hw.css")
    for js_name in ("graph.js", "timeline.js", "app.js"):
        shutil.copy2(STATIC_DIR / js_name, LIVE_DIR / js_name)

    _copy_frames(frames_dir)
    _write_compare_bundle()
    (LIVE_DIR / "captions.json").write_text(json.dumps(_CAPTIONS, indent=2), encoding="utf-8")

    html = (
        (STATIC_DIR / "index.html")
        .read_text(encoding="utf-8")
        .replace('href="static/theme.css"', 'href="assets/hw.css"')
        .replace('src="static/graph.js"', 'src="live/graph.js"')
        .replace('src="static/timeline.js"', 'src="live/timeline.js"')
        .replace('src="static/app.js"', 'src="live/app.js"')
        .replace(
            '<script src="live/graph.js">',
            '<script>window.HANGWATCH_STATIC_REPLAY = true;</script>\n<script src="live/graph.js">',
            1,
        )
    )
    out_html = ROOT / "docs" / "live.html"
    out_html.write_text(html, encoding="utf-8")
    return out_html


def main() -> int:
    """Build ``docs/live.html``, ``docs/live/``, and ``docs/assets/hw.css``."""
    out = build_live_bundle()
    print(f"Built {out.relative_to(ROOT).as_posix()}, docs/live/, and docs/assets/hw.css")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
