"""Build static GitHub Pages replay bundle (``docs/live.html`` + ``docs/live/``)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from hangwatch.dashboard.frames import frames_from_capture

ROOT = Path(__file__).resolve().parent.parent
STATIC_INDEX = ROOT / "hangwatch" / "dashboard" / "static" / "index.html"
LIVE_DIR = ROOT / "docs" / "live"


def build_live_bundle() -> Path:
    """Copy ``samples/live_session`` if present, else build a 6-frame bugs->fixed replay."""
    frames_dir = LIVE_DIR / "frames"
    if LIVE_DIR.exists():
        shutil.rmtree(LIVE_DIR)
    frames_dir.mkdir(parents=True, exist_ok=True)

    live_src = ROOT / "samples" / "live_session"
    if (live_src / "session.json").is_file() and (live_src / "frames").is_dir():
        shutil.copy2(live_src / "session.json", LIVE_DIR / "session.json")
        for item in sorted((live_src / "frames").glob("*.json")):
            shutil.copy2(item, frames_dir / item.name)
    else:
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
            (frames_dir / f"{idx:04d}.json").write_text(
                json.dumps(frame, indent=2), encoding="utf-8"
            )
        meta = {
            "target": all_frames[0]["target"] if all_frames else "QNX 8.0.0 x86_64",
            "interval_s": 2.0,
            "frame_count": len(all_frames),
            "source": "samples/incident_bugs -> samples/incident_fixed",
        }
        (LIVE_DIR / "session.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    html = STATIC_INDEX.read_text(encoding="utf-8").replace(
        "<script>",
        "<script>window.HANGWATCH_STATIC_REPLAY = true;</script>\n<script>",
        1,
    )
    out_html = ROOT / "docs" / "live.html"
    out_html.write_text(html, encoding="utf-8")
    return out_html


def main() -> int:
    """Build ``docs/live.html`` and ``docs/live/`` replay frames."""
    out = build_live_bundle()
    print(f"Built {out.relative_to(ROOT).as_posix()} and docs/live/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
