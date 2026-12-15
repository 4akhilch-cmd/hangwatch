"""Parser for QNX ``slog2info`` output."""

from __future__ import annotations

import re

from hangwatch.model import LogEvent

_LOG_RE = re.compile(
    r"^([A-Z][a-z]{2}\s+\d+\s+\d{2}:\d{2}:\d{2}\.\d+)\s+(\S+)\s+(\S+)\s+(\d+)\s*(.*)$"
)


_MIN_BUFSET_PARTS = 2


def _split_bufset_pid(token: str) -> tuple[str, int | None]:
    """Split ``<bufset>.<pid>[..<instance>]`` into ``(bufset, pid)``."""
    parts = token.split(".")
    bufset = parts[0]
    if len(parts) >= _MIN_BUFSET_PARTS and parts[1].isdigit():
        return bufset, int(parts[1])
    return bufset, None


def parse_slog2(text: str, source_file: str = "slog2info.txt") -> list[LogEvent]:
    """Parse ``slog2info`` text into a list of :class:`LogEvent` records."""
    events: list[LogEvent] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        match = _LOG_RE.match(line)
        if not match:
            continue
        bufset, pid = _split_bufset_pid(match.group(2))
        buffer_name = match.group(3).rstrip("*")
        events.append(
            LogEvent(
                timestamp=match.group(1),
                bufset=bufset,
                pid=pid,
                buffer=buffer_name,
                code=int(match.group(4)),
                message=match.group(5).strip(),
                raw_line=line.rstrip(),
                source_ref=f"{source_file}:{line_no}",
            )
        )
    return events
