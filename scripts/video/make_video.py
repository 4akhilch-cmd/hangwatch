"""Build video/hangwatch_demo.mp4 (and silent + SRT + 5s contact sheets) from real footage.

Usage:
    .venv\\Scripts\\python scripts\\video\\make_video.py
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from capture_browser import capture_browser_segments
from common import (
    CHECK_DIR,
    DOCS_DIR,
    FPS,
    HEIGHT,
    VIDEO_DIR,
    WIDTH,
    WORK_DIR,
    find_caption_font,
    find_ffmpeg_tools,
    media_duration,
    probe_media,
    run_cmd,
)
from narration import (
    CaptionCue,
    ScriptLine,
    mix_narration_track,
    parse_video_script,
    render_caption_png,
    split_into_caption_chunks,
    synthesize_tts_batch,
    write_srt,
)
from PIL import Image, ImageDraw, ImageFont
from render_terminal import TerminalOptions, TerminalRenderResult, render_terminal_video

XFADE_S = 0.3
MIN_ENDCARD_LINES = 2
HARD_LIMIT_DURATION_S = 178.0
LIVE_PASS_FLIP_OFFSET_S = 12.6
CHECK_STEP_S = 5
SHEET_COLS = 4
SHEET_ROWS = 4

ORDERED_VOICE_KEYS = (
    "hero",
    "live_bug",
    "live_pass",
    "term_watch",
    "term_slog2",
    "term_verify",
    "term_lint",
    "term_hostage",
    "system_hostage",
    "matrix",
    "codelab",
    "endcard",
)

# Synced v2 voice lines (every fact said once, "shows" not "proves", matched to on-screen events)
V2_VOICE: dict[str, str] = {
    "hero": "Hangwatch catches QNX 8.0 hangs live, names the lock, and verifies the fix.",
    "live_bug": (
        "Live on QNX 8.0, Hangwatch flags both deadlocks, names stats_lock "
        "and cfg_lock from ELF symbols, and spots the 95 percent FIFO hog."
    ),
    "live_pass": (
        "When the fixed builds deploy, every hang clears and the release gate flips to Pass."
    ),
    "term_watch": (
        "Here is the live QNX 8.0 QEMU target built with SDP 8.0 qcc and mkqnximage. "
        "We start the bug workloads and run hangwatch watch. "
        "Within seconds it confirms the deadlocks and freezes a SHA-256 incident bundle."
    ),
    "term_slog2": (
        "Detection runs on QNX itself. hangwatchd reads procfs at /dev/hangwatch, "
        "extracts mutex owners, logs confirmations to slog2, "
        "and triggers tracelogger for a kernel trace."
    ),
    "term_verify": (
        "Now we deploy the fixed builds on the same target. "
        "hangwatch verify diffs before against after: every critical and high finding is fixed, "
        "and the CI release gate passes."
    ),
    "term_lint": (
        "Before code even ships, hangwatch lint catches four QNX hang patterns in C "
        "and links mutex_demo.c:67 straight to the live daemon confirmation and verified fix."
    ),
    "term_hostage": (
        "It is not limited to our demos. Stopping QNX's own devc-ser8250 serial driver "
        "with SIGSTOP immediately flags the console shell as a hostage client."
    ),
    "system_hostage": (
        "The interactive HTML report shows the stopped devc-ser8250 driver, "
        "both REPLY-blocked shells, the exact pidin lines, and the recommended fix."
    ),
    "matrix": (
        "Across fifty-five runs and nine scenarios on QNX 8.0, Hangwatch passes "
        "fifty-five of fifty-five with zero false alarms across 118 to 132 threads per scan."
    ),
    "codelab": (
        "We also submitted a twenty-minute hands-on QNX Codelab "
        "so any developer can reproduce and fix these hangs."
    ),
    "endcard": "Download release v1.0.0 or try the live replay in your browser.",
}


@dataclass
class SegmentRecord:
    key: str
    path: str
    start_s: float
    duration_s: float


def _match_script_lines(script_lines: list[ScriptLine]) -> dict[str, str]:
    """Pull matching lines from docs/VIDEO_SCRIPT.md while preserving v2 split & dedup."""
    voice = dict(V2_VOICE)
    if not script_lines:
        return voice

    def pick(pred: object) -> str | None:
        for sl in script_lines:
            if callable(pred) and pred(sl):
                return sl.text
        return None

    voice["hero"] = script_lines[0].text
    if len(script_lines) >= MIN_ENDCARD_LINES:
        voice["endcard"] = script_lines[-1].text

    mapping = {
        "term_watch": lambda s: "hangwatch watch" in s.raw_shot or "uname" in s.raw_shot,
        "term_verify": lambda s: "verify" in s.raw_shot or "verify" in s.text.lower(),
        "term_lint": lambda s: "lint" in s.raw_shot or "lint" in s.text.lower(),
        "matrix": lambda s: (
            "MATRIX.md" in s.raw_shot or "fifty-five" in s.text.lower() or "55" in s.text
        ),
        "codelab": lambda s: "codelabs" in s.raw_shot or "codelab" in s.text.lower(),
    }
    for key, pred in mapping.items():
        matched = pick(pred)
        if matched:
            voice[key] = matched.replace("proves", "shows")
    return voice


def _plan_durations(
    key_to_wav: dict[str, Path], wav_durations: dict[str, float]
) -> tuple[dict[str, float], tuple[float, ...]]:
    """Compute tight segment durations: zero gaps > 2s and total inside 2:30-2:50."""

    def dur(key: str, floor_s: float = 0.0, pad_s: float = 0.85) -> float:
        return round(max(floor_s, wav_durations[str(key_to_wav[key])] + pad_s), 2)

    live_bug_dur = wav_durations[str(key_to_wav["live_bug"])]
    live_pass_dur = wav_durations[str(key_to_wav["live_pass"])]
    live_pass_start = max(LIVE_PASS_FLIP_OFFSET_S, round(live_bug_dur + 0.65, 2))
    live_total = round(live_pass_start + live_pass_dur + 0.8, 2)

    browser_durations = {
        "hero": dur("hero", floor_s=8.4, pad_s=0.75),
        "live_present": live_total,
        "system_hostage": dur("system_hostage", floor_s=7.5, pad_s=0.85),
        "matrix": dur("matrix", floor_s=8.5, pad_s=0.85),
        "codelab": dur("codelab", floor_s=7.0, pad_s=0.85),
        "endcard": dur("endcard", floor_s=6.5, pad_s=1.0),
    }
    term_beat_mins = (
        dur("term_watch", floor_s=14.0, pad_s=0.8),
        dur("term_slog2", floor_s=10.0, pad_s=0.8),
        dur("term_verify", floor_s=10.0, pad_s=0.8),
        dur("term_lint", floor_s=10.0, pad_s=0.8),
        dur("term_hostage", floor_s=8.0, pad_s=0.8),
    )

    est_total = sum(browser_durations.values()) + sum(term_beat_mins) - 6 * XFADE_S
    print(f"[video] planned total duration: {est_total:.1f}s")
    return browser_durations, term_beat_mins


def concat_with_xfade(
    segments: list[tuple[str, Path]],
    out_path: Path,
    ffmpeg: str,
    ffprobe: str,
    xfade_s: float = XFADE_S,
) -> tuple[list[SegmentRecord], float]:
    """Concatenate normalized 1080p 30fps segments with 0.3s crossfade transitions."""
    durs = [media_duration(p, ffprobe) for _, p in segments]
    records: list[SegmentRecord] = []
    cur_start = 0.0
    for idx, ((key, path), dur) in enumerate(zip(segments, durs, strict=True)):
        records.append(
            SegmentRecord(
                key=key,
                path=str(path),
                start_s=round(cur_start, 3),
                duration_s=round(dur, 3),
            )
        )
        cur_start += dur - (xfade_s if idx < len(segments) - 1 else 0.0)
    total_dur = cur_start

    cmd = [ffmpeg, "-y"]
    for _, path in segments:
        cmd += ["-i", str(path)]

    filters = [f"[{i}:v]settb=AVTB,fps={FPS},format=yuv420p[v{i}]" for i in range(len(segments))]
    prev = "v0"
    offset = 0.0
    for i in range(1, len(segments)):
        offset += durs[i - 1] - xfade_s
        nxt = f"xf{i}" if i < len(segments) - 1 else "vout"
        filters.append(
            f"[{prev}][v{i}]xfade=transition=fade:duration={xfade_s:.3f}:offset={offset:.3f}[{nxt}]"
        )
        prev = nxt

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[vout]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(FPS),
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    run_cmd(cmd)
    return records, round(total_dur, 3)


def burn_captions(
    base_video: Path,
    cues: list[CaptionCue],
    out_video: Path,
    ffmpeg: str,
) -> None:
    """Overlay pre-rendered rounded-box caption PNGs onto base_video."""
    active_cues = [c for c in cues if c.png_path is not None and c.png_path.exists()]
    if not active_cues:
        run_cmd([ffmpeg, "-y", "-i", str(base_video), "-c", "copy", str(out_video)])
        return

    cmd = [ffmpeg, "-y", "-i", str(base_video)]
    for cue in active_cues:
        cmd += ["-i", str(cue.png_path)]

    filters: list[str] = []
    prev = "0:v"
    for idx, cue in enumerate(active_cues, start=1):
        out_lbl = f"c{idx}" if idx < len(active_cues) else "vout"
        win = f"between(t,{cue.start_s:.3f},{cue.end_s:.3f})"
        filters.append(f"[{prev}][{idx}:v]overlay=0:0:enable='{win}'[{out_lbl}]")
        prev = out_lbl

    out_video.parent.mkdir(parents=True, exist_ok=True)
    cmd += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[vout]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(FPS),
        "-movflags",
        "+faststart",
        str(out_video),
    ]
    run_cmd(cmd)


def _build_cue_specs(
    seg_by_key: dict[str, SegmentRecord],
    term_res: TerminalRenderResult,
    live_bug_dur: float,
) -> list[tuple[str, float, float, str]]:
    """Map each voice key to its exact on-screen window (start within 0.35s of segment)."""
    hero = seg_by_key["hero"]
    live = seg_by_key["live_present"]
    pass_offset = max(LIVE_PASS_FLIP_OFFSET_S, round(live_bug_dur + 0.55, 2))
    specs: list[tuple[str, float, float, str]] = [
        ("hero", hero.start_s + 0.25, hero.start_s + hero.duration_s - 0.20, "bottom"),
        (
            "live_bug",
            live.start_s + 0.25,
            live.start_s + pass_offset - 0.15,
            "bottom_edge",
        ),
        (
            "live_pass",
            live.start_s + pass_offset + 0.05,
            live.start_s + live.duration_s - 0.20,
            "bottom_edge",
        ),
    ]
    term_start = seg_by_key["terminal"].start_s
    term_keys = ("term_watch", "term_slog2", "term_verify", "term_lint", "term_hostage")
    for b_idx, t_key in enumerate(term_keys):
        if b_idx < len(term_res.beats):
            b = term_res.beats[b_idx]
            specs.append(
                (t_key, term_start + b.start_s + 0.25, term_start + b.end_s - 0.25, "bottom_edge")
            )

    for b_key in ("system_hostage", "matrix", "codelab", "endcard"):
        rec = seg_by_key[b_key]
        specs.append((b_key, rec.start_s + 0.25, rec.start_s + rec.duration_s - 0.25, "bottom"))
    return specs


def _build_caption_cues(
    seg_by_key: dict[str, SegmentRecord],
    term_res: TerminalRenderResult,
    voice: dict[str, str],
    key_to_wav: dict[str, Path],
    wav_durations: dict[str, float],
) -> tuple[list[CaptionCue], list[dict[str, object]]]:
    """Create synchronized caption cards, PNG overlays, and a voice timing log."""
    cap_dir = WORK_DIR / "captions"
    cap_dir.mkdir(parents=True, exist_ok=True)
    for old in cap_dir.glob("*.png"):
        old.unlink(missing_ok=True)

    cues: list[CaptionCue] = []
    voice_log: list[dict[str, object]] = []
    cue_id = 1
    live_bug_dur = wav_durations[str(key_to_wav["live_bug"])]
    for key, win_start, win_end, pos in _build_cue_specs(seg_by_key, term_res, live_bug_dur):
        wav_path = key_to_wav[key]
        spoken_dur = wav_durations[str(wav_path)]
        cards = split_into_caption_chunks(voice[key], max_words_per_line=11)
        if not cards:
            continue
        voice_log.append(
            {
                "key": key,
                "start_s": round(win_start, 2),
                "spoken_end_s": round(win_start + spoken_dur, 2),
                "window_end_s": round(win_end, 2),
                "text": voice[key],
            }
        )
        total_words = sum(len(" ".join(c).split()) for c in cards)
        disp_dur = min(max(spoken_dur + 0.25, 2.0), max(1.0, win_end - win_start))
        t_cursor = win_start
        for c_idx, card_lines in enumerate(cards):
            w_cnt = len(" ".join(card_lines).split())
            card_dur = disp_dur * (w_cnt / float(max(1, total_words)))
            c_start = t_cursor
            c_end = min(win_end, t_cursor + card_dur)
            png_path = cap_dir / f"cap_{cue_id:03d}_{key}.png"
            render_caption_png(card_lines, png_path, position=pos)
            cues.append(
                CaptionCue(
                    index=cue_id,
                    start_s=round(c_start, 3),
                    end_s=round(max(c_start + 0.4, c_end), 3),
                    text="\n".join(card_lines),
                    position=pos,
                    wav_path=wav_path if c_idx == 0 else None,
                    png_path=png_path,
                )
            )
            t_cursor = c_end
            cue_id += 1
    return cues, voice_log


def extract_check_frames_and_sheets(
    video_path: Path, check_dir: Path, ffmpeg: str, duration_s: float
) -> tuple[list[Path], list[Path]]:
    """Extract one PNG every 5s into video/check/ and assemble labeled 4x4 contact sheets."""
    check_dir.mkdir(parents=True, exist_ok=True)
    for old in check_dir.glob("*.png"):
        old.unlink(missing_ok=True)

    frames: list[Path] = []
    t = 0
    while t < duration_s:
        out_png = check_dir / f"frame_{t:03d}s.png"
        run_cmd(
            [ffmpeg, "-y", "-ss", f"{t:.2f}", "-i", str(video_path), "-frames:v", "1", str(out_png)]
        )
        frames.append(out_png)
        t += CHECK_STEP_S

    sheets: list[Path] = []
    tile_w, tile_h = 480, 270
    per_sheet = SHEET_COLS * SHEET_ROWS
    font = ImageFont.truetype(str(find_caption_font()), 22)
    for s_idx in range(0, len(frames), per_sheet):
        batch = frames[s_idx : s_idx + per_sheet]
        sheet = Image.new("RGB", (SHEET_COLS * tile_w, SHEET_ROWS * tile_h), (11, 13, 18))
        draw = ImageDraw.Draw(sheet)
        for i, fp in enumerate(batch):
            r, c = divmod(i, SHEET_COLS)
            with Image.open(fp) as im:
                thumb = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            ox, oy = c * tile_w, r * tile_h
            sheet.paste(thumb, (ox, oy))
            sec = (s_idx + i) * CHECK_STEP_S
            lbl = f"{sec // 60}:{sec % 60:02d}"
            draw.rectangle([ox + 6, oy + 6, ox + 78, oy + 36], fill=(0, 0, 0))
            draw.text((ox + 12, oy + 8), lbl, font=font, fill=(255, 255, 255))
        sheet_path = check_dir / f"contact_sheet_{s_idx // per_sheet + 1}.png"
        sheet.save(sheet_path, "PNG")
        sheets.append(sheet_path)
    return frames, sheets


def _verify_and_write_manifest(
    final_mp4: Path,
    silent_mp4: Path,
    seg_records: list[SegmentRecord],
    meta: dict[str, object],
    tools: tuple[str, str],
) -> None:
    """Validate final MP4 via ffprobe, extract 5s frames + contact sheets, write manifest."""
    ffmpeg, ffprobe = tools
    info = probe_media(final_mp4, ffprobe)
    final_dur = float(info["format"]["duration"])
    v_streams = [s for s in info["streams"] if s.get("codec_type") == "video"]
    a_streams = [s for s in info["streams"] if s.get("codec_type") == "audio"]
    assert v_streams, "Missing video stream!"
    assert a_streams, "Missing audio stream!"
    vw, vh = int(v_streams[0]["width"]), int(v_streams[0]["height"])
    assert (vw, vh) == (WIDTH, HEIGHT), f"Expected 1920x1080, got {vw}x{vh}"
    assert final_dur < HARD_LIMIT_DURATION_S, f"Video too long: {final_dur:.2f}s"

    frames, sheets = extract_check_frames_and_sheets(final_mp4, CHECK_DIR, ffmpeg, final_dur)
    v_codec = v_streams[0].get("codec_name")
    a_codec = a_streams[0].get("codec_name")
    manifest = {
        "final_mp4": str(final_mp4),
        "final_bytes": final_mp4.stat().st_size,
        "silent_mp4": str(silent_mp4),
        "silent_bytes": silent_mp4.stat().st_size,
        "srt": str(VIDEO_DIR / "captions.srt"),
        "duration_s": round(final_dur, 3),
        "width": vw,
        "height": vh,
        "video_codec": v_codec,
        "audio_codec": a_codec,
        "segments": [asdict(r) for r in seg_records],
        "terminal_beats": meta["terminal_beats"],
        "voice_log": meta["voice_log"],
        "check_frames": [str(f) for f in frames],
        "contact_sheets": [str(s) for s in sheets],
    }
    (WORK_DIR / "build_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("\n=== BUILD COMPLETE ===")
    print(f"Final video:    {final_mp4} ({final_mp4.stat().st_size / (1024 * 1024):.2f} MB)")
    print(f"Silent video:   {silent_mp4} ({silent_mp4.stat().st_size / (1024 * 1024):.2f} MB)")
    print(f"Duration:       {final_dur:.2f}s ({int(final_dur // 60)}:{final_dur % 60:05.2f})")
    print(f"Resolution:     {vw}x{vh} | {v_codec} + {a_codec}")
    print(f"Check frames:   {len(frames)} PNGs + {len(sheets)} contact sheets in {CHECK_DIR}")


def main() -> None:
    ffmpeg, ffprobe = find_ffmpeg_tools()
    print(f"[video] ffmpeg:  {ffmpeg}")
    print(f"[video] ffprobe: {ffprobe}")

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    tts_dir = WORK_DIR / "tts"
    tts_dir.mkdir(parents=True, exist_ok=True)

    script_lines = parse_video_script(DOCS_DIR / "VIDEO_SCRIPT.md")
    voice = _match_script_lines(script_lines)
    print(f"[video] parsed {len(script_lines)} voice lines from docs/VIDEO_SCRIPT.md")

    key_to_wav = {k: tts_dir / f"{k}.wav" for k in ORDERED_VOICE_KEYS}
    print("[video] synthesizing narration (rate -1, 150ms sentence pauses)...")
    wav_durations = synthesize_tts_batch(
        [(voice[k], key_to_wav[k]) for k in ORDERED_VOICE_KEYS], rate=-1, pause_ms=150
    )
    for k in ORDERED_VOICE_KEYS:
        print(f"  [tts] {k:15s}: {wav_durations[str(key_to_wav[k])]:5.2f}s")

    browser_durations, term_beat_mins = _plan_durations(key_to_wav, wav_durations)

    print("[video] rendering 96x28 terminal footage via pyte + Pillow...")
    term_res = render_terminal_video(
        VIDEO_DIR / "take.typescript",
        VIDEO_DIR / "take.timing",
        WORK_DIR / "seg_terminal.mp4",
        ffmpeg,
        TerminalOptions(beat_min_durations=term_beat_mins),
    )
    print(f"  [terminal] rendered {term_res.duration_s:.2f}s across {len(term_res.beats)} beats")

    print("[video] capturing browser footage via Playwright...")
    browser_paths = capture_browser_segments(WORK_DIR, ffmpeg, browser_durations)

    story_segments: list[tuple[str, Path]] = [
        ("hero", browser_paths["hero"]),
        ("live_present", browser_paths["live_present"]),
        ("terminal", term_res.video_path),
        ("system_hostage", browser_paths["system_hostage"]),
        ("matrix", browser_paths["matrix"]),
        ("codelab", browser_paths["codelab"]),
        ("endcard", browser_paths["endcard"]),
    ]
    print("[video] concatenating segments with 0.3s crossfades...")
    concat_mp4 = WORK_DIR / "concat_base.mp4"
    seg_records, total_dur = concat_with_xfade(story_segments, concat_mp4, ffmpeg, ffprobe)
    for _, seg_path in story_segments:
        seg_path.unlink(missing_ok=True)
    seg_by_key = {r.key: r for r in seg_records}
    print(f"  [concat] total duration: {total_dur:.2f}s")

    cues, voice_log = _build_caption_cues(seg_by_key, term_res, voice, key_to_wav, wav_durations)
    srt_path = VIDEO_DIR / "captions.srt"
    write_srt(cues, srt_path)
    print(f"[video] wrote {srt_path} ({len(cues)} cues)")

    silent_mp4 = VIDEO_DIR / "hangwatch_demo_silent.mp4"
    print("[video] burning captions into silent master...")
    burn_captions(concat_mp4, cues, silent_mp4, ffmpeg)
    concat_mp4.unlink(missing_ok=True)

    narration_m4a = WORK_DIR / "narration.m4a"
    print("[video] mixing narration audio track...")
    mix_narration_track(cues, total_dur, narration_m4a, ffmpeg)

    final_mp4 = VIDEO_DIR / "hangwatch_demo.mp4"
    print("[video] muxing final H.264 + AAC video...")
    run_cmd(
        [
            ffmpeg,
            "-y",
            "-i",
            str(silent_mp4),
            "-i",
            str(narration_m4a),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-shortest",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ]
    )
    narration_m4a.unlink(missing_ok=True)
    meta = {"terminal_beats": [asdict(b) for b in term_res.beats], "voice_log": voice_log}
    _verify_and_write_manifest(final_mp4, silent_mp4, seg_records, meta, (ffmpeg, ffprobe))


if __name__ == "__main__":
    main()
