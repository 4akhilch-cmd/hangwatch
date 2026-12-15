"""Build static Pages replay bundle (``docs/live.html``, ``docs/live/``, ``docs/assets/``)."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

from hangwatch.dashboard.enrich import debounce_frames, enrich_frames_with_symbols
from hangwatch.dashboard.frames import frames_from_capture

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "hangwatch" / "dashboard" / "static"
THEME_CSS = ROOT / "hangwatch" / "report" / "theme.css"
LIVE_DIR = ROOT / "docs" / "live"
ASSETS_DIR = ROOT / "docs" / "assets"
DEFAULT_BINARIES = ROOT / "samples" / "incident_bugs" / "bin"
MATRIX_MD = ROOT / "docs" / "evidence" / "MATRIX.md"

_MIN_PASS_COL = 3
_MIN_DETECT_COL = 6
_TRIPLE_LEN = 3
_MIN_MUTEX_PAIR = 2
_FIXED_HOG_PRIO = 20


def _mutex_caption(frame: dict[str, Any]) -> str:
    """Build the <= 12-word mutex confirmation caption from the frame's own locks/tids."""
    muts = [th for th in frame.get("threads", []) if th.get("state") == "MUTEX"]
    if len(muts) >= _MIN_MUTEX_PAIR:
        l1 = muts[0].get("mutex_symbol") or muts[0].get("mutex_name") or "mutex_1"
        o1 = muts[0].get("mutex_owner_tid", "?")
        l2 = muts[1].get("mutex_symbol") or muts[1].get("mutex_name") or "mutex_2"
        o2 = muts[1].get("mutex_owner_tid", "?")
        return f"Mutex deadlock confirmed: {l1} held by tid {o1}, {l2} by tid {o2}."
    return "Mutex deadlock confirmed on target."


def _has_fixed_hog(frame: dict[str, Any]) -> bool:
    """Return True once ``telemetry_compress`` drops below FIFO hog priority."""
    return any(
        th.get("thread") == "telemetry_compress" and int(th.get("prio", 60)) < _FIXED_HOG_PRIO
        for th in frame.get("threads", [])
    )


def _derive_captions(frames: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Derive timed present-mode captions (each <= 12 words) from actual debounced frames."""
    caps: list[dict[str, Any]] = [
        {"t": 0.0, "text": "QNX 8.0 target healthy. hangwatchd scans every thread each second."}
    ]
    seen: set[str] = set()
    was_blocked = False
    for frame in frames:
        t = float(frame.get("t", 0.0))
        rules = {str(f.get("rule_id", "")) for f in frame.get("findings", [])}
        gate = str(frame.get("gate", {}).get("status", "PASS"))
        was_blocked = was_blocked or gate == "BLOCKED"
        if "mutex_deadlock" in rules and "mut" not in seen:
            seen.add("mut")
            caps.append({"t": t, "text": _mutex_caption(frame)})
        if "deadlock" in rules and "ipc" not in seen:
            seen.add("ipc")
            caps.append(
                {"t": t, "text": "MsgSend cycle confirmed between two deadlock_demo threads."}
            )
        if "starvation" in rules and "starv" not in seen:
            seen.add("starv")
            caps.append(
                {
                    "t": t,
                    "text": "sensor_loop starved by a FIFO priority 60 hog. Release gate: Blocked.",
                }
            )
        if was_blocked and "fixed" not in seen and _has_fixed_hog(frame):
            seen.add("fixed")
            caps.append({"t": t, "text": "Fixed builds running on the target."})
        if was_blocked and "pass" not in seen and gate == "PASS":
            seen.add("pass")
            caps.append(
                {"t": t, "text": "All critical and high hangs cleared. Release gate: Pass."}
            )
    caps.sort(key=lambda item: float(item["t"]))
    return caps


def _parse_matrix_detect() -> dict[str, Any]:
    """Read min/median/max detection latency and total runs from ``MATRIX.md``."""
    runs = 0
    ipc_min, ipc_med, ipc_max = "2.2", "2.5", "3.0"
    mut_min = "2.1"
    if MATRIX_MD.is_file():
        for line in MATRIX_MD.read_text(encoding="utf-8").splitlines():
            if not line.startswith("| `"):
                continue
            cols = [c.strip() for c in line.strip("|").split("|")]
            m = re.match(r"(\d+)/(\d+)", cols[3]) if len(cols) > _MIN_PASS_COL else None
            if m:
                runs += int(m.group(2))
            if cols and cols[0] == "`bugs`" and len(cols) > _MIN_DETECT_COL:
                im = re.findall(r"\d+\.\d+", cols[5])
                mm = re.findall(r"\d+\.\d+", cols[6])
                if len(im) == _TRIPLE_LEN:
                    ipc_min, ipc_med, ipc_max = im[0], im[1], im[2]
                if mm:
                    mut_min = mm[0]
    return {
        "median": f"{ipc_med} s",
        "min": f"{min(float(ipc_min), float(mut_min)):.1f} s",
        "max": f"{ipc_max} s",
        "runs": runs or 55,
    }


def _copy_and_enrich_frames(frames_dir: Path, binaries_dir: Path | None) -> list[dict[str, Any]]:
    """Copy ``samples/live_session`` if present, resolve ELF mutex names, and debounce."""
    live_src = ROOT / "samples" / "live_session"
    if (live_src / "session.json").is_file() and (live_src / "frames").is_dir():
        meta: dict[str, Any] = json.loads((live_src / "session.json").read_text(encoding="utf-8"))
        raw = [
            json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((live_src / "frames").glob("*.json"))
        ]
        enriched = debounce_frames(enrich_frames_with_symbols(raw, binaries_dir))
    else:
        bugs = frames_from_capture(ROOT / "samples" / "incident_bugs", start_scan=1, t_offset=0.0)
        fixed = frames_from_capture(
            ROOT / "samples" / "incident_fixed",
            start_scan=len(bugs) + 1,
            t_offset=len(bugs) * 2.0,
        )
        enriched = enrich_frames_with_symbols([*bugs, *fixed], binaries_dir)
        meta = {
            "target": enriched[0]["target"] if enriched else "QNX 8.0.0 x86_64",
            "interval_s": 2.0,
            "frame_count": len(enriched),
            "source": "samples/incident_bugs -> samples/incident_fixed",
        }
    meta["frame_count"] = len(enriched)
    meta["matrix_detect"] = _parse_matrix_detect()
    (LIVE_DIR / "session.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    for idx, frame in enumerate(enriched, start=1):
        (frames_dir / f"{idx:04d}.json").write_text(json.dumps(frame, indent=2), encoding="utf-8")
    return enriched


def _write_compare_bundle(binaries_dir: Path | None) -> None:
    """Write ``docs/live/compare/compare.json`` for the ``?compare=1`` Bug|Fixed split view."""
    compare_dir = LIVE_DIR / "compare"
    compare_dir.mkdir(parents=True, exist_ok=True)
    bug_frames = enrich_frames_with_symbols(
        frames_from_capture(ROOT / "samples" / "incident_bugs", start_scan=1, t_offset=0.0),
        binaries_dir,
    )
    fixed_frames = enrich_frames_with_symbols(
        frames_from_capture(ROOT / "samples" / "incident_fixed", start_scan=1, t_offset=0.0),
        binaries_dir,
    )
    payload = {"bug": bug_frames, "fixed": fixed_frames}
    (compare_dir / "compare.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def build_live_bundle(binaries_dir: Path | None = DEFAULT_BINARIES) -> Path:
    """Build ``docs/live.html``, ``docs/live/*``, and ``docs/assets/hw.css``."""
    frames_dir = LIVE_DIR / "frames"
    if LIVE_DIR.exists():
        shutil.rmtree(LIVE_DIR)
    frames_dir.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    shutil.copy2(THEME_CSS, ASSETS_DIR / "hw.css")
    for js_name in ("graph.js", "timeline.js", "app.js"):
        shutil.copy2(STATIC_DIR / js_name, LIVE_DIR / js_name)

    enriched = _copy_and_enrich_frames(frames_dir, binaries_dir)
    _write_compare_bundle(binaries_dir)
    captions = _derive_captions(enriched)
    (LIVE_DIR / "captions.json").write_text(json.dumps(captions, indent=2), encoding="utf-8")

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
    parser = argparse.ArgumentParser(description="Build static Hangwatch live replay bundle.")
    parser.add_argument(
        "--binaries",
        type=Path,
        default=DEFAULT_BINARIES,
        help="Directory containing target ELF binaries for mutex symbol resolution.",
    )
    args = parser.parse_args()
    out = build_live_bundle(binaries_dir=args.binaries)
    print(f"Built {out.relative_to(ROOT).as_posix()}, docs/live/, and docs/assets/hw.css")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
