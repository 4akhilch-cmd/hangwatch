"""Sanitize captured QNX sample folders for licence-safe publication.

The QNX non-commercial licence forbids publishing performance evaluations of
QNX's own software (confirmed by the hackathon organiser ruling on Devpost);
measurements of our own demo programs (deadlock_demo, hog_demo, mutex_demo,
hangwatchd) are permitted.

This script filters:
- ``hogs.txt``: keeps only the header, blank block separators, ``[idle]`` rows,
  and rows whose PID belongs to our own demo processes (looked up in ``pidin.txt``).
- ``slog2info.txt``: keeps only lines whose buffer set starts with ``lens_`` or
  ``hangwatch``.

``pidin.txt``, ``pidin_info.txt``, and ``*.build`` files are left untouched.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from hangwatch.parsers.pidin import parse_pidin

ALLOWED_PROCS = frozenset(
    {"deadlock_demo", "hog_demo", "mutex_demo", "inversion_demo", "orphan_demo", "hangwatchd"}
)
ALLOWED_BUFSET_PREFIXES = ("lens_", "hangwatch")

_HOGS_PID_RE = re.compile(r"^\s*(\d+)\s+(\S+)")
_SLOG_BUFSET_RE = re.compile(r"^[A-Z][a-z]{2}\s+\d+\s+\d{2}:\d{2}:\d{2}\.\d+\s+(\S+)")


def _allowed_pids_from_pidin(pidin_path: Path) -> set[int]:
    """Return PIDs in ``pidin.txt`` whose process basename is in ``ALLOWED_PROCS``."""
    if not pidin_path.is_file():
        return set()
    threads = parse_pidin(pidin_path.read_text(encoding="utf-8"))
    return {t.pid for t in threads if Path(t.process_name).name in ALLOWED_PROCS}


def sanitize_hogs(hogs_path: Path, allowed_pids: set[int]) -> int:
    """Filter ``hogs.txt`` in place and return the count of kept data rows."""
    if not hogs_path.is_file():
        return 0
    kept: list[str] = []
    data_rows = 0
    for line in hogs_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or (stripped.startswith("PID") and "MSEC" in stripped):
            kept.append(line)
            continue
        match = _HOGS_PID_RE.match(line)
        if not match:
            continue
        pid = int(match.group(1))
        name = match.group(2)
        if name == "[idle]" or pid in allowed_pids:
            kept.append(line)
            data_rows += 1
    hogs_path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return data_rows


def sanitize_slog2(slog_path: Path) -> int:
    """Filter ``slog2info.txt`` in place and return the count of kept lines."""
    if not slog_path.is_file():
        return 0
    kept: list[str] = []
    for line in slog_path.read_text(encoding="utf-8").splitlines():
        match = _SLOG_BUFSET_RE.match(line)
        if not match:
            continue
        bufset = match.group(1).split(".")[0]
        if bufset.startswith(ALLOWED_BUFSET_PREFIXES):
            kept.append(line)
    text = "\n".join(kept) + ("\n" if kept else "")
    slog_path.write_text(text, encoding="utf-8")
    return len(kept)


def sanitize_folder(folder: Path) -> tuple[int, int]:
    """Sanitize ``hogs.txt`` and ``slog2info.txt`` in ``folder``."""
    allowed_pids: set[int] = set()
    for pidin_path in sorted(folder.glob("pidin*.txt")):
        allowed_pids |= _allowed_pids_from_pidin(pidin_path)
    hogs_kept = sanitize_hogs(folder / "hogs.txt", allowed_pids)
    slog_kept = sanitize_slog2(folder / "slog2info.txt")
    return hogs_kept, slog_kept


def main(argv: list[str]) -> int:
    """Run sanitization on all sample folders passed as CLI arguments."""
    folders = (
        [Path(arg) for arg in argv]
        if argv
        else [
            Path("samples/healthy"),
            Path("samples/demo_live"),
        ]
    )
    for folder in folders:
        hogs_kept, slog_kept = sanitize_folder(folder)
        print(f"Sanitized {folder}: hogs rows={hogs_kept}, slog2 lines={slog_kept}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
