"""Render real script(1) terminal footage (take.typescript + take.timing) at 1080p 30fps."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import pyte
from common import FPS, HEIGHT, WIDTH, find_caption_font, find_mono_fonts
from PIL import Image, ImageDraw, ImageFont

COLS = 96
ROWS = 28
TITLE_TEXT = "QNX 8.0 target (QEMU x86_64) - WSL"

OUTER_BG = (7, 9, 13)
TERM_BG = (11, 13, 18)
TITLE_BG = (18, 21, 28)
BORDER_COL = (35, 40, 52)
DEFAULT_FG = (230, 233, 239)
MUTED_FG = (160, 168, 184)

XTERM_BASE16_END = 16
XTERM_CUBE_END = 232
XTERM_GRAY_END = 255
HEX_RGB_LEN = 6
ADV_TIMING_FIELDS = 3
CLASSIC_TIMING_FIELDS = 2
INITIAL_CLEAR_SKIP_IDX = 3
TYPING_DELAY_CEILING_S = 0.12
TYPING_DELAY_CAP_S = 0.010

ANSI_PALETTE: dict[str, tuple[int, int, int]] = {
    "default": DEFAULT_FG,
    "black": (18, 21, 28),
    "red": (248, 113, 113),
    "green": (74, 222, 128),
    "brown": (251, 191, 36),
    "yellow": (251, 191, 36),
    "blue": (129, 140, 248),
    "magenta": (192, 132, 252),
    "cyan": (56, 189, 248),
    "white": (230, 233, 239),
    "brightblack": (107, 115, 134),
    "brightred": (252, 165, 165),
    "brightgreen": (134, 239, 172),
    "brightbrown": (253, 224, 71),
    "brightyellow": (253, 224, 71),
    "brightblue": (165, 180, 252),
    "brightmagenta": (216, 180, 254),
    "brightcyan": (125, 211, 252),
    "brightwhite": (255, 255, 255),
}


@dataclass(frozen=True)
class TerminalOptions:
    idle_threshold_s: float = 0.7
    idle_compressed_s: float = 0.45
    beat_min_durations: tuple[float, ...] = ()
    tail_hold_s: float = 1.5


@dataclass
class TerminalBeat:
    index: int
    start_s: float
    end_s: float
    summary: str


@dataclass
class TerminalRenderResult:
    video_path: Path
    duration_s: float
    beats: list[TerminalBeat]


@dataclass
class _TerminalCanvas:
    base_img: Image.Image
    font_reg: ImageFont.FreeTypeFont
    font_bold: ImageFont.FreeTypeFont
    cell_w: int
    cell_h: int
    grid_x: int
    grid_y: int


def _xterm_256_color(idx: int) -> tuple[int, int, int]:
    """Convert xterm 256-color index to RGB."""
    base16 = [
        ANSI_PALETTE["black"],
        ANSI_PALETTE["red"],
        ANSI_PALETTE["green"],
        ANSI_PALETTE["yellow"],
        ANSI_PALETTE["blue"],
        ANSI_PALETTE["magenta"],
        ANSI_PALETTE["cyan"],
        ANSI_PALETTE["white"],
        ANSI_PALETTE["brightblack"],
        ANSI_PALETTE["brightred"],
        ANSI_PALETTE["brightgreen"],
        ANSI_PALETTE["brightyellow"],
        ANSI_PALETTE["brightblue"],
        ANSI_PALETTE["brightmagenta"],
        ANSI_PALETTE["brightcyan"],
        ANSI_PALETTE["brightwhite"],
    ]
    if 0 <= idx < XTERM_BASE16_END:
        return base16[idx]
    if XTERM_BASE16_END <= idx < XTERM_CUBE_END:
        n = idx - XTERM_BASE16_END
        levels = (0, 95, 135, 175, 215, 255)
        return (levels[n // 36], levels[(n % 36) // 6], levels[n % 6])
    if XTERM_CUBE_END <= idx <= XTERM_GRAY_END:
        v = 8 + (idx - XTERM_CUBE_END) * 10
        return (v, v, v)
    return DEFAULT_FG


def _resolve_color(color: str, *, is_bg: bool = False, bold: bool = False) -> tuple[int, int, int]:
    if not color or color == "default":
        return TERM_BG if is_bg else DEFAULT_FG
    if color in ANSI_PALETTE:
        if bold and not is_bg and f"bright{color}" in ANSI_PALETTE:
            return ANSI_PALETTE[f"bright{color}"]
        return ANSI_PALETTE[color]
    if len(color) == HEX_RGB_LEN:
        try:
            return (int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16))
        except ValueError:
            pass
    if color.isdigit():
        return _xterm_256_color(int(color))
    return TERM_BG if is_bg else DEFAULT_FG


def _parse_timing(timing_path: Path) -> list[tuple[float, int]]:
    """Parse classic `<delay> <bytes>` or util-linux advanced `O <delay> <bytes>`."""
    entries: list[tuple[float, int]] = []
    for raw_line in timing_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= ADV_TIMING_FIELDS and parts[0] in {"O", "I", "H", "S", "M"}:
            if parts[0] == "O":
                entries.append((float(parts[1]), int(parts[2])))
        elif len(parts) >= CLASSIC_TIMING_FIELDS:
            entries.append((float(parts[0]), int(parts[1])))
    return entries


def _load_typescript(typescript_path: Path) -> bytes:
    raw = typescript_path.read_bytes()
    if raw.startswith(b"Script started on "):
        nl = raw.find(b"\n")
        if nl != -1:
            return raw[nl + 1 :]
    return raw


def _compress_delay(delay: float, opts: TerminalOptions) -> float:
    if delay > opts.idle_threshold_s:
        return opts.idle_compressed_s
    if delay <= TYPING_DELAY_CEILING_S:
        return min(delay, TYPING_DELAY_CAP_S)
    return min(delay, opts.idle_compressed_s)


def _build_timeline(
    data: bytes,
    entries: list[tuple[float, int]],
    opts: TerminalOptions,
) -> tuple[list[tuple[float, bytes]], list[tuple[float, float]], float]:
    """Group events into screen-clear beats, trim idle typing, and hold each result screen."""
    beat_groups: list[list[tuple[float, bytes]]] = [[]]
    pos = 0
    for idx, (delay, nbytes) in enumerate(entries):
        chunk = data[pos : pos + nbytes]
        pos += nbytes
        is_clear = (b"\x1b[2J" in chunk) or (b"\x1b[H\x1b[2J" in chunk)
        if is_clear and idx > INITIAL_CLEAR_SKIP_IDX and beat_groups[-1]:
            beat_groups.append([(delay, chunk)])
        else:
            beat_groups[-1].append((delay, chunk))

    timeline: list[tuple[float, bytes]] = []
    beat_spans: list[tuple[float, float]] = []
    cur_t = 0.0
    for b_idx, group in enumerate(beat_groups):
        b_start = cur_t
        for e_idx, (delay, chunk) in enumerate(group):
            d = 0.05 if (e_idx == 0) else _compress_delay(delay, opts)
            cur_t += d
            timeline.append((cur_t, chunk))
        min_dur = opts.beat_min_durations[b_idx] if b_idx < len(opts.beat_min_durations) else 0.0
        b_dur = cur_t - b_start
        if b_dur < min_dur:
            cur_t += min_dur - b_dur
        elif b_idx == len(beat_groups) - 1:
            cur_t += opts.tail_hold_s
        beat_spans.append((b_start, cur_t))

    return timeline, beat_spans, cur_t


def _build_canvas() -> _TerminalCanvas:
    """Create a full-width 96x28 terminal window at 30-32px font with a bottom caption band."""
    reg_path, bold_path = find_mono_fonts()
    title_font_path = find_caption_font()
    caption_band_h = 122
    title_h = 36
    pad_x, pad_y = 24, 8

    chosen_size = 30
    chosen_cell_h = 31
    for sz in (32, 31, 30):
        f_test = ImageFont.truetype(str(reg_path), sz)
        cw = max(1, round(f_test.getlength("M")))
        asc, desc = f_test.getmetrics()
        ch = min(asc + desc, 32)
        if COLS * cw + pad_x * 2 <= WIDTH - 24 and ROWS * ch + title_h + pad_y * 2 <= (
            HEIGHT - caption_band_h - 10
        ):
            chosen_size = sz
            chosen_cell_h = ch
            break

    font_reg = ImageFont.truetype(str(reg_path), chosen_size)
    font_bold = ImageFont.truetype(str(bold_path), chosen_size)
    font_title = ImageFont.truetype(str(title_font_path), 18)

    cell_w = max(1, round(font_reg.getlength("M")))
    cell_h = chosen_cell_h

    win_w = COLS * cell_w + pad_x * 2
    win_h = title_h + ROWS * cell_h + pad_y * 2
    win_x = (WIDTH - win_w) // 2
    win_y = max(8, (HEIGHT - caption_band_h - win_h) // 2)

    base_img = Image.new("RGB", (WIDTH, HEIGHT), OUTER_BG)
    draw = ImageDraw.Draw(base_img)
    draw.rounded_rectangle(
        [win_x, win_y, win_x + win_w, win_y + win_h],
        radius=12,
        fill=TERM_BG,
        outline=BORDER_COL,
        width=2,
    )
    draw.rounded_rectangle(
        [win_x + 1, win_y + 1, win_x + win_w - 1, win_y + title_h],
        radius=11,
        fill=TITLE_BG,
    )
    draw.rectangle(
        [win_x + 1, win_y + title_h - 12, win_x + win_w - 1, win_y + title_h],
        fill=TITLE_BG,
    )
    draw.line(
        [(win_x + 1, win_y + title_h), (win_x + win_w - 1, win_y + title_h)],
        fill=BORDER_COL,
        width=1,
    )
    dot_y = win_y + title_h // 2
    for idx, col in enumerate(((248, 113, 113), (251, 191, 36), (74, 222, 128))):
        dx = win_x + 20 + idx * 18
        draw.ellipse([dx - 5, dot_y - 5, dx + 5, dot_y + 5], fill=col)

    tw = font_title.getlength(TITLE_TEXT)
    draw.text(
        (win_x + (win_w - tw) / 2, win_y + (title_h - 22) / 2),
        TITLE_TEXT,
        font=font_title,
        fill=MUTED_FG,
    )
    return _TerminalCanvas(
        base_img=base_img,
        font_reg=font_reg,
        font_bold=font_bold,
        cell_w=cell_w,
        cell_h=cell_h,
        grid_x=win_x + pad_x,
        grid_y=win_y + title_h + pad_y,
    )


def _cell_style(ch: pyte.screens.Char) -> tuple[tuple[int, int, int], tuple[int, int, int], bool]:
    fg = _resolve_color(ch.fg, is_bg=False, bold=ch.bold)
    bg = _resolve_color(ch.bg, is_bg=True, bold=False)
    if ch.reverse:
        return bg, fg, ch.bold
    return fg, bg, ch.bold


def _render_row(
    draw: ImageDraw.ImageDraw,
    line: dict[int, pyte.screens.Char],
    y: int,
    canvas: _TerminalCanvas,
) -> None:
    col_idx = 0
    while col_idx < COLS:
        fg_rgb, bg_rgb, is_bold = _cell_style(line[col_idx])
        run_chars = [line[col_idx].data or " "]
        end_col = col_idx + 1
        while end_col < COLS:
            if _cell_style(line[end_col]) == (fg_rgb, bg_rgb, is_bold):
                run_chars.append(line[end_col].data or " ")
                end_col += 1
            else:
                break
        text = "".join(run_chars)
        x = canvas.grid_x + col_idx * canvas.cell_w
        if bg_rgb != TERM_BG:
            draw.rectangle(
                [x, y, canvas.grid_x + end_col * canvas.cell_w, y + canvas.cell_h],
                fill=bg_rgb,
            )
        if text.strip():
            fnt = canvas.font_bold if is_bold else canvas.font_reg
            draw.text((x, y), text, font=fnt, fill=fg_rgb)
        col_idx = end_col


def _render_screen_bytes(scr: pyte.Screen, canvas: _TerminalCanvas) -> bytes:
    img = canvas.base_img.copy()
    draw = ImageDraw.Draw(img)
    for row_idx in range(ROWS):
        _render_row(draw, scr.buffer[row_idx], canvas.grid_y + row_idx * canvas.cell_h, canvas)

    if not scr.cursor.hidden and 0 <= scr.cursor.y < ROWS and 0 <= scr.cursor.x < COLS:
        cx = canvas.grid_x + scr.cursor.x * canvas.cell_w
        cy = canvas.grid_y + scr.cursor.y * canvas.cell_h
        draw.rectangle(
            [cx, cy + canvas.cell_h - 4, cx + canvas.cell_w - 1, cy + canvas.cell_h - 1],
            fill=ANSI_PALETTE["blue"],
        )
    return img.tobytes()


def _record_beat_summary(
    scr: pyte.Screen, t: float, beat_spans: list[tuple[float, float]], summaries: list[str]
) -> None:
    for b_i, (bs, be) in enumerate(beat_spans):
        if bs <= t <= be and not summaries[b_i]:
            for row in scr.display:
                s = row.strip()
                if s.startswith("$ "):
                    summaries[b_i] = s
                    break


def _open_ffmpeg_pipe(ffmpeg: str, out_path: Path) -> subprocess.Popen[bytes]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-g",
        str(FPS * 2),
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    return subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )


def render_terminal_video(
    typescript_path: Path,
    timing_path: Path,
    out_path: Path,
    ffmpeg: str,
    opts: TerminalOptions | None = None,
) -> TerminalRenderResult:
    """Render take.typescript + take.timing into a 1920x1080 30fps H.264 MP4."""
    cfg = opts or TerminalOptions()
    timeline, beat_spans, total_duration = _build_timeline(
        _load_typescript(typescript_path), _parse_timing(timing_path), cfg
    )
    total_frames = max(1, round(total_duration * FPS))
    canvas = _build_canvas()
    proc = _open_ffmpeg_pipe(ffmpeg, out_path)
    assert proc.stdin is not None

    screen = pyte.Screen(COLS, ROWS)
    stream = pyte.ByteStream(screen)
    ev_idx = 0
    cached_frame = _render_screen_bytes(screen, canvas)
    beat_summaries = [""] * len(beat_spans)

    for frame_idx in range(total_frames):
        t = frame_idx / FPS
        dirty = False
        while ev_idx < len(timeline) and timeline[ev_idx][0] <= t:
            stream.feed(timeline[ev_idx][1])
            ev_idx += 1
            dirty = True
        if dirty:
            cached_frame = _render_screen_bytes(screen, canvas)
            _record_beat_summary(screen, t, beat_spans, beat_summaries)
        proc.stdin.write(cached_frame)

    proc.stdin.close()
    stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg terminal encode failed ({rc}):\n{stderr[-2000:]}")

    beats = [
        TerminalBeat(
            index=i,
            start_s=round(bs, 3),
            end_s=round(be, 3),
            summary=beat_summaries[i] or f"beat-{i + 1}",
        )
        for i, (bs, be) in enumerate(beat_spans)
    ]
    return TerminalRenderResult(
        video_path=out_path,
        duration_s=round(total_frames / FPS, 3),
        beats=beats,
    )
