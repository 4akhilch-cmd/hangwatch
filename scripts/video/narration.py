"""Parse docs/VIDEO_SCRIPT.md, synthesize Windows TTS WAVs, build SRT and caption PNGs."""

from __future__ import annotations

import json
import re
import wave
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from common import HEIGHT, WIDTH, find_caption_font, run_cmd
from PIL import Image, ImageDraw, ImageFont

MIN_TABLE_COLS = 4
FULL_TABLE_COLS = 5
SINGLE_LINE_CHAR_LIMIT = 64


@dataclass
class ScriptLine:
    index: int
    raw_shot: str
    text: str


@dataclass
class CaptionCue:
    index: int
    start_s: float
    end_s: float
    text: str
    position: str
    wav_path: Path | None = None
    png_path: Path | None = None


def parse_video_script(script_md: Path) -> list[ScriptLine]:
    """Extract voice-over lines from the markdown shot list table in docs/VIDEO_SCRIPT.md."""
    lines: list[ScriptLine] = []
    if not script_md.exists():
        return lines

    for raw in script_md.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < MIN_TABLE_COLS or not cells[0].isdigit():
            continue
        idx = int(cells[0])
        shot_desc = cells[3] if len(cells) >= FULL_TABLE_COLS else cells[2]
        voice_cell = cells[-1]
        m = re.search(r'"([^"]+)"', voice_cell)
        text = m.group(1) if m else re.sub(r"\(\d+\s*w\)\s*$", "", voice_cell).strip()
        text = text.replace("`", "").strip()
        if text:
            lines.append(ScriptLine(index=idx, raw_shot=shot_desc, text=text))
    return lines


def split_into_caption_chunks(text: str, max_words_per_line: int = 11) -> list[list[str]]:
    """Split a voice-over sentence into caption cards of <= 2 lines, <= 12 words/line."""
    words = text.split()
    if not words:
        return []
    max_per_card = max_words_per_line * 2
    if len(words) <= max_per_card:
        return [_wrap_two_lines(words, max_words_per_line)]

    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    cards: list[list[str]] = []
    buf: list[str] = []
    for sent in sentences:
        sw = sent.split()
        if not sw:
            continue
        if buf and len(buf) + len(sw) > max_per_card:
            cards.extend(_chunk_words_to_cards(buf, max_words_per_line))
            buf = list(sw)
        else:
            buf.extend(sw)
    if buf:
        cards.extend(_chunk_words_to_cards(buf, max_words_per_line))
    return cards


def _chunk_words_to_cards(words: list[str], max_words_per_line: int) -> list[list[str]]:
    max_per_card = max_words_per_line * 2
    if len(words) <= max_per_card:
        return [_wrap_two_lines(words, max_words_per_line)]
    n_cards = (len(words) + max_per_card - 1) // max_per_card
    per = (len(words) + n_cards - 1) // n_cards
    return [
        _wrap_two_lines(words[i : i + per], max_words_per_line) for i in range(0, len(words), per)
    ]


def _wrap_two_lines(words: list[str], max_words_per_line: int) -> list[str]:
    if len(words) <= max_words_per_line and len(" ".join(words)) <= SINGLE_LINE_CHAR_LIMIT:
        return [" ".join(words)]
    best_split = min(max_words_per_line, max(1, len(words) // 2))
    best_diff = 10**9
    lo = max(1, len(words) - max_words_per_line)
    hi = min(len(words), max_words_per_line) + 1
    for i in range(lo, hi):
        l1 = " ".join(words[:i])
        l2 = " ".join(words[i:])
        diff = abs(len(l1) - len(l2))
        if diff < best_diff:
            best_diff = diff
            best_split = i
    line1 = " ".join(words[:best_split])
    line2 = " ".join(words[best_split:])
    return [line1, line2] if line2 else [line1]


def _tts_clean_text(text: str) -> str:
    """Make technical tokens pronounce cleanly in Windows SAPI."""
    replacements = [
        ("devc-ser8250", "dev-c ser 8250"),
        ("hangwatchd", "hang watch daemon"),
        ("slog2info", "s-log 2 info"),
        ("slog2", "s-log 2"),
        ("tracelogger", "trace logger"),
        ("procfs", "proc f-s"),
        ("/proc/<pid>/as", "proc pid address space"),
        ("/dev/hangwatch", "slash dev slash hangwatch"),
        ("/dev/ser1", "slash dev slash ser 1"),
        ("stats_lock", "stats lock"),
        ("cfg_lock", "config lock"),
        ("mutex_demo.c:67", "mutex demo dot c line 67"),
        ("SIGSTOP", "sig stop"),
        ("SHA-256", "sha 256"),
        ("QEMU", "Q-E-M-U"),
        ("SDP 8.0", "S-D-P 8.0"),
        ("ELF", "E-L-F"),
        ("FIFO", "F-I-F-O"),
        ("IPC", "I-P-C"),
        ("qcc", "Q-C-C"),
        ("mkqnximage", "make QNX image"),
        ("v1.0.0", "version 1.0.0"),
        ("55/55", "55 of 55"),
        ("4akhilch-cmd.github.io/hangwatch", "the Hangwatch GitHub Pages site"),
    ]
    out = text
    for old, new in replacements:
        out = out.replace(old, new)
    return out


def _build_ssml(text: str, pause_ms: int = 150) -> str:
    """Build SSML with explicit pauses between sentences."""
    cleaned = _tts_clean_text(text)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    body = f'<break time="{pause_ms}ms"/> '.join(xml_escape(s) for s in sentences)
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'
        f"{body}</speak>"
    )


def synthesize_tts_batch(
    items: list[tuple[str, Path]],
    *,
    preferred_voices: tuple[str, ...] = ("Microsoft David Desktop", "Microsoft Zira Desktop"),
    rate: int = -1,
    pause_ms: int = 150,
) -> dict[str, float]:
    """Synthesize all (text, wav_path) pairs with SSML sentence pauses in one PowerShell call."""
    if not items:
        return {}

    manifest_path = items[0][1].parent / "_tts_jobs.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    jobs = [
        {"ssml": _build_ssml(text, pause_ms=pause_ms), "path": str(path)} for text, path in items
    ]
    manifest_path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")

    voices_ps = ", ".join(f"'{v}'" for v in preferred_voices)
    ps_script = f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$installed = $synth.GetInstalledVoices() | ForEach-Object {{ $_.VoiceInfo.Name }}
$preferred = @({voices_ps})
foreach ($v in $preferred) {{
    if ($installed -contains $v) {{
        $synth.SelectVoice($v)
        break
    }}
}}
$synth.Rate = {rate}
$synth.Volume = 100
$jobs = Get-Content -Raw -Encoding UTF8 '{manifest_path}' | ConvertFrom-Json
foreach ($j in $jobs) {{
    $synth.SetOutputToWaveFile($j.path)
    $synth.SpeakSsml($j.ssml)
}}
$synth.SetOutputToNull()
$synth.Dispose()
"""
    run_cmd(["powershell", "-NoProfile", "-Command", ps_script])

    durations: dict[str, float] = {}
    for _, wav_path in items:
        with wave.open(str(wav_path), "rb") as wf:
            durations[str(wav_path)] = wf.getnframes() / float(wf.getframerate())
    return durations


def render_caption_png(lines: list[str], out_path: Path, position: str = "bottom") -> None:
    """Render a transparent 1920x1080 RGBA caption overlay (34px semibold white on 80% black)."""
    font_path = find_caption_font()
    font = ImageFont.truetype(str(font_path), 34)
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    ascent, descent = font.getmetrics()
    line_h = ascent + descent + 8
    widths = [round(font.getlength(ln)) for ln in lines]
    max_w = max(widths) if widths else 0

    pad_x = 30
    pad_y = 14
    box_w = min(WIDTH - 120, max_w + pad_x * 2)
    box_h = len(lines) * line_h - 6 + pad_y * 2
    box_x = (WIDTH - box_w) // 2

    if position == "top":
        box_y = 22
    elif position == "bottom_edge":
        box_y = HEIGHT - box_h - 8
    else:
        box_y = HEIGHT - box_h - 22

    draw.rounded_rectangle(
        [box_x, box_y, box_x + box_w, box_y + box_h],
        radius=14,
        fill=(0, 0, 0, 204),
        outline=(255, 255, 255, 36),
        width=1,
    )

    y = box_y + pad_y - 2
    for ln, lw in zip(lines, widths, strict=True):
        tx = (WIDTH - lw) // 2
        draw.text((tx + 1, y + 1), ln, font=font, fill=(0, 0, 0, 180))
        draw.text((tx, y), ln, font=font, fill=(255, 255, 255, 255))
        y += line_h

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


def _fmt_srt_time(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h = ms // 3600000
    ms %= 3600000
    m = ms // 60000
    ms %= 60000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(cues: list[CaptionCue], srt_path: Path) -> None:
    blocks: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        blocks.append(
            f"{idx}\n{_fmt_srt_time(cue.start_s)} --> {_fmt_srt_time(cue.end_s)}\n{cue.text}\n"
        )
    srt_path.parent.mkdir(parents=True, exist_ok=True)
    srt_path.write_text("\n".join(blocks), encoding="utf-8")


def mix_narration_track(
    cues: list[CaptionCue],
    total_duration_s: float,
    out_audio: Path,
    ffmpeg: str,
) -> None:
    """Place each caption WAV at its exact cue start time onto a clean stereo 44.1 kHz AAC track."""
    wav_cues = [c for c in cues if c.wav_path is not None and c.wav_path.exists()]
    if not wav_cues:
        run_cmd(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-t",
                f"{total_duration_s:.3f}",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(out_audio),
            ]
        )
        return

    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r=44100:cl=stereo:d={total_duration_s:.3f}",
    ]
    filter_parts: list[str] = []
    mix_inputs = ["[0:a]"]
    for i, cue in enumerate(wav_cues, start=1):
        cmd += ["-i", str(cue.wav_path)]
        delay_ms = max(0, round(cue.start_s * 1000))
        filter_parts.append(
            f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms}[a{i}]"
        )
        mix_inputs.append(f"[a{i}]")

    filter_parts.append(
        f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:"
        f"dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
    )
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    cmd += [
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[aout]",
        "-t",
        f"{total_duration_s:.3f}",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(out_audio),
    ]
    run_cmd(cmd)
