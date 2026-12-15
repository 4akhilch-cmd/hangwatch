"""Parser for QNX ``pidin -F "%a %b %28n %h %p %J %B"`` output."""

from __future__ import annotations

import re
from dataclasses import dataclass

from hangwatch.model import Thread

_PRIO_RE = re.compile(r"^(\d+)([A-Za-z]?)$")
# MUTEX rows: "(0x4507044010) 1888279-03 #0" = sync address, owner pid-tid
_MUTEX_RE = re.compile(r"^\((0x[0-9a-fA-F]+)\)\s+(\d+)-(\d+)")


@dataclass(frozen=True)
class _Columns:
    """Column start offsets derived from the ``pidin`` header line."""

    pid_end: int
    tid_end: int
    name_start: int
    thread_start: int
    prio_start: int
    state_start: int
    blocked_start: int


def _parse_header(header: str) -> _Columns:
    """Locate column boundaries from the ``pidin`` header."""
    pid_pos = header.index("pid")
    tid_pos = header.index("tid")
    return _Columns(
        pid_end=pid_pos + len("pid"),
        tid_end=tid_pos + len("tid"),
        name_start=header.index("name"),
        thread_start=header.index("thread name"),
        prio_start=header.index("prio"),
        state_start=header.index("STATE"),
        blocked_start=header.index("Blocked"),
    )


def _parse_prio(raw: str) -> tuple[int, str]:
    """Split a priority token like ``60f`` or ``255i`` into ``(prio, policy)``."""
    match = _PRIO_RE.match(raw.strip())
    if not match:
        return 0, ""
    return int(match.group(1)), match.group(2).lower()


def _parse_blocked_int(raw: str) -> int | None:
    """Parse ``Blocked`` as an integer when it is a plain decimal pid/tid."""
    token = raw.strip()
    if token.isdigit():
        return int(token)
    return None


def _parse_row(line: str, cols: _Columns, source_ref: str = "") -> Thread | None:
    """Parse a single ``pidin`` data row using header column positions."""
    pid_str = line[: cols.pid_end].strip()
    tid_str = line[cols.pid_end : cols.tid_end].strip()
    if not pid_str.isdigit() or not tid_str.isdigit():
        return None
    prio_raw = line[cols.prio_start : cols.state_start].strip()
    prio, policy = _parse_prio(prio_raw)
    blocked_raw = line[cols.blocked_start :].strip()
    state = line[cols.state_start : cols.blocked_start].strip()
    owner = _MUTEX_RE.match(blocked_raw) if state == "MUTEX" else None
    return Thread(
        pid=int(pid_str),
        tid=int(tid_str),
        process_name=line[cols.name_start : cols.thread_start].strip(),
        thread_name=line[cols.thread_start : cols.prio_start].strip(),
        prio=prio,
        policy=policy,
        state=state,
        blocked_raw=blocked_raw,
        blocked_int=int(owner.group(2)) if owner else _parse_blocked_int(blocked_raw),
        raw_line=line.rstrip(),
        mutex_owner_tid=int(owner.group(3)) if owner else None,
        sync_addr=owner.group(1) if owner else "",
        owner_source="pidin" if owner else "",
        source_ref=source_ref,
    )


def parse_pidin(text: str, source_file: str = "pidin.txt") -> list[Thread]:
    """Parse ``pidin`` output into a list of :class:`Thread` records."""
    lines = text.splitlines()
    header_idx: int | None = None
    for idx, line in enumerate(lines):
        if "pid" in line and "STATE" in line and "Blocked" in line:
            header_idx = idx
            break
    if header_idx is None:
        return []
    cols = _parse_header(lines[header_idx])
    threads: list[Thread] = []
    for offset, line in enumerate(lines[header_idx + 1 :], start=header_idx + 2):
        if not line.strip():
            continue
        thread = _parse_row(line, cols, source_ref=f"{source_file}:{offset}")
        if thread is not None:
            threads.append(thread)
    return threads
