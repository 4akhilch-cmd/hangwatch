"""Shared utilities for the Hangwatch demo video build pipeline."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import static_ffmpeg
except ImportError:
    static_ffmpeg = None

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = REPO_ROOT / "docs"
VIDEO_DIR = REPO_ROOT / "video"
WORK_DIR = VIDEO_DIR / "work"
CHECK_DIR = VIDEO_DIR / "check"

WIDTH = 1920
HEIGHT = 1080
FPS = 30


def _winget_ffmpeg_bin() -> Path:
    """First winget-installed FFmpeg bin folder (Windows), or a path that does not exist."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return Path("winget-ffmpeg-not-found")
    hits = sorted((Path(local) / "Microsoft" / "WinGet" / "Packages").glob("*FFmpeg*/*/bin"))
    return hits[0] if hits else Path("winget-ffmpeg-not-found")


@dataclass(frozen=True)
class NormalizeOptions:
    trim_start: float = 0.0
    duration: float | None = None
    fps: int = FPS
    width: int = WIDTH
    height: int = HEIGHT


def _is_runnable(exe: Path) -> bool:
    try:
        if not exe.exists():
            return False
        res = subprocess.run(
            [str(exe), "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except OSError:
        return False


def find_ffmpeg_tools() -> tuple[str, str]:
    """Return runnable (ffmpeg, ffprobe) executable paths."""
    env_ff = os.environ.get("FFMPEG_PATH")
    env_fp = os.environ.get("FFPROBE_PATH")
    if env_ff and _is_runnable(Path(env_ff)):
        fp_default = str(Path(env_ff).with_name("ffprobe.exe"))
        fp = env_fp if (env_fp and _is_runnable(Path(env_fp))) else fp_default
        return env_ff, fp

    winget_bin = _winget_ffmpeg_bin()
    winget_ff = winget_bin / "ffmpeg.exe"
    winget_fp = winget_bin / "ffprobe.exe"
    if _is_runnable(winget_ff) and _is_runnable(winget_fp):
        return str(winget_ff), str(winget_fp)

    path_ff = shutil.which("ffmpeg")
    path_fp = shutil.which("ffprobe")
    if path_ff and path_fp and _is_runnable(Path(path_ff)) and _is_runnable(Path(path_fp)):
        return path_ff, path_fp

    if static_ffmpeg is not None:
        ff, fp = static_ffmpeg.run.get_or_fetch_platform_executables_else_raise()
        if _is_runnable(Path(ff)) and _is_runnable(Path(fp)):
            return str(ff), str(fp)

    raise RuntimeError(
        "Could not find a runnable ffmpeg + ffprobe. Install ffmpeg on PATH or static-ffmpeg."
    )


def find_mono_fonts() -> tuple[Path, Path]:
    """Return (regular, bold) monospace TTF paths on Windows."""
    fonts_dir = Path(r"C:\Windows\Fonts")
    candidates = [
        ("CascadiaMono.ttf", "CascadiaMonoBold.ttf"),
        ("CascadiaMono.ttf", "CascadiaMono.ttf"),
        ("consola.ttf", "consolab.ttf"),
        ("lucon.ttf", "lucon.ttf"),
    ]
    for reg_name, bold_name in candidates:
        reg = fonts_dir / reg_name
        if reg.exists():
            bold = fonts_dir / bold_name
            return reg, bold if bold.exists() else reg
    raise FileNotFoundError("No monospace TTF font found in C:\\Windows\\Fonts")


def find_caption_font() -> Path:
    """Return a clean semibold sans-serif TTF path for burned-in captions."""
    fonts_dir = Path(r"C:\Windows\Fonts")
    for name in ("seguisb.ttf", "segoeuib.ttf", "segoeui.ttf", "arialbd.ttf", "arial.ttf"):
        p = fonts_dir / name
        if p.exists():
            return p
    raise FileNotFoundError("No sans-serif TTF font found in C:\\Windows\\Fonts")


def run_cmd(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if check and res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{res.stdout[-2000:]}\nSTDERR:\n{res.stderr[-2000:]}"
        )
    return res


def probe_media(path: Path, ffprobe: str) -> dict[str, Any]:
    res = run_cmd(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    return json.loads(res.stdout)


def media_duration(path: Path, ffprobe: str) -> float:
    info = probe_media(path, ffprobe)
    return float(info["format"]["duration"])


def normalize_segment(
    src: Path,
    dst: Path,
    ffmpeg: str,
    opts: NormalizeOptions | None = None,
) -> None:
    """Re-encode any segment to uniform 1920x1080 30 fps yuv420p H.264 (video-only)."""
    cfg = opts or NormalizeOptions()
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y"]
    if cfg.trim_start > 0:
        cmd += ["-ss", f"{cfg.trim_start:.3f}"]
    cmd += ["-i", str(src)]
    if cfg.duration is not None:
        cmd += ["-t", f"{cfg.duration:.3f}"]
    vf = (
        f"scale={cfg.width}:{cfg.height}:force_original_aspect_ratio=decrease,"
        f"pad={cfg.width}:{cfg.height}:(ow-iw)/2:(oh-ih)/2:color=#0B0D12,"
        f"fps={cfg.fps},format=yuv420p"
    )
    cmd += [
        "-an",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-g",
        str(cfg.fps * 2),
        "-movflags",
        "+faststart",
        str(dst),
    ]
    run_cmd(cmd)
