"""Snapshot collection from a local capture directory."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from qnx_lens.model import BuildEntry, Snapshot, SystemInfo
from qnx_lens.parsers import (
    parse_buildfile,
    parse_hogs,
    parse_pidin,
    parse_pidin_info,
    parse_slog2,
)


def _read_optional(path: Path) -> str:
    """Read UTF-8 text from ``path`` if it exists, otherwise return empty string."""
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _load_buildfiles(folder: Path) -> list[BuildEntry]:
    """Parse all ``*.build`` files in ``folder`` sorted by filename."""
    entries: list[BuildEntry] = []
    for build_path in sorted(folder.glob("*.build")):
        text = build_path.read_text(encoding="utf-8", errors="replace")
        entries.extend(parse_buildfile(text, build_path.name))
    return entries


def _infer_capture_time(folder: Path, last_log_ts: str) -> str:
    """Determine a human-readable capture timestamp from logs or file mtime."""
    if last_log_ts:
        return last_log_ts
    pidin_path = folder / "pidin.txt"
    if pidin_path.is_file():
        dt = datetime.fromtimestamp(pidin_path.stat().st_mtime, tz=UTC)
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    return ""


def load_snapshot(folder: Path) -> Snapshot:
    """Load and parse a QNX diagnostic capture folder into a :class:`Snapshot`."""
    info_text = _read_optional(folder / "pidin_info.txt")
    info = parse_pidin_info(info_text) if info_text else SystemInfo()
    threads = parse_pidin(_read_optional(folder / "pidin.txt"))
    cpu, hogs_ncpus = parse_hogs(
        _read_optional(folder / "hogs.txt"),
        ncpus_hint=info.ncpus,
    )
    logs = parse_slog2(_read_optional(folder / "slog2info.txt"))
    build_entries = _load_buildfiles(folder)
    ncpus = max(info.ncpus, hogs_ncpus)
    last_ts = logs[-1].timestamp if logs else ""
    return Snapshot(
        source=str(folder),
        threads=threads,
        cpu=cpu,
        logs=logs,
        info=info,
        build_entries=build_entries,
        ncpus=ncpus,
        capture_time=_infer_capture_time(folder, last_ts),
    )
