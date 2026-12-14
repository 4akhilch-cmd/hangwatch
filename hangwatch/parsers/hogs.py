"""Parser for QNX ``hogs -i 3 -s 2`` output."""

from __future__ import annotations

import re

from hangwatch.model import ProcessCpu

_ROW_RE = re.compile(r"^\s*(\d+)\s+(\S+)\s+(\d+)\s+(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%\s+(.*)$")


def _extract_last_block(text: str) -> list[str]:
    """Return the lines of the last non-empty iteration block in ``hogs`` output."""
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append(current)
                current = []
            continue
        if stripped.startswith("PID") and "MSEC" in stripped:
            continue
        current.append(line)
    if current:
        blocks.append(current)
    return blocks[-1] if blocks else []


def _parse_raw_rows(lines: list[str]) -> list[tuple[int, str, int, float, float, str]]:
    """Parse raw numeric columns from a single ``hogs`` block."""
    rows: list[tuple[int, str, int, float, float, str]] = []
    for line in lines:
        match = _ROW_RE.match(line)
        if not match:
            continue
        pid = int(match.group(1))
        name = match.group(2)
        msec = int(match.group(3))
        pids_pct = float(match.group(4))
        sys_pct = float(match.group(5))
        memory = match.group(6).strip()
        rows.append((pid, name, msec, pids_pct, sys_pct, memory))
    return rows


def parse_hogs(text: str, ncpus_hint: int | None = None) -> tuple[list[ProcessCpu], int]:
    """Parse the last iteration of ``hogs`` output.

    Returns ``(entries, ncpus)`` where ``ncpus`` is derived from the number of
    ``[idle]`` rows in the block, falling back to ``ncpus_hint`` or ``1``.
    """
    block = _extract_last_block(text)
    raw_rows = _parse_raw_rows(block)
    idle_count = sum(1 for row in raw_rows if row[1] == "[idle]")
    ncpus = idle_count if idle_count > 0 else (ncpus_hint or 1)
    entries = [
        ProcessCpu(
            pid=pid,
            name=name,
            msec=msec,
            pids_pct=pids_pct,
            sys_pct=sys_pct,
            memory=memory,
            cpu_equiv=round(pids_pct * ncpus / 100.0, 4),
            is_idle=(name == "[idle]"),
        )
        for pid, name, msec, pids_pct, sys_pct, memory in raw_rows
    ]
    return entries, ncpus
