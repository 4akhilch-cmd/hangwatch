"""Parser for QNX ``hogs -i 3 -s 2`` output."""

from __future__ import annotations

import re

from hangwatch.model import ProcessCpu

_ROW_RE = re.compile(r"^\s*(\d+)\s+(\S+)\s+(\d+)\s+(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%\s+(.*)$")


def _extract_last_block(text: str) -> list[tuple[int, str]]:
    """Return ``(line_no, line)`` pairs of the last non-empty block in ``hogs`` output."""
    blocks: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append(current)
                current = []
            continue
        if stripped.startswith("PID") and "MSEC" in stripped:
            continue
        current.append((line_no, line))
    if current:
        blocks.append(current)
    return blocks[-1] if blocks else []


def _parse_raw_rows(
    lines: list[tuple[int, str]],
) -> list[tuple[int, int, str, int, float, float, str]]:
    """Parse raw numeric columns from a single ``hogs`` block with 1-based line numbers."""
    rows: list[tuple[int, int, str, int, float, float, str]] = []
    for line_no, line in lines:
        match = _ROW_RE.match(line)
        if not match:
            continue
        rows.append(
            (
                line_no,
                int(match.group(1)),
                match.group(2),
                int(match.group(3)),
                float(match.group(4)),
                float(match.group(5)),
                match.group(6).strip(),
            )
        )
    return rows


def parse_hogs(
    text: str,
    ncpus_hint: int | None = None,
    source_file: str = "hogs.txt",
) -> tuple[list[ProcessCpu], int]:
    """Parse the last iteration of ``hogs`` output."""
    block = _extract_last_block(text)
    raw_rows = _parse_raw_rows(block)
    idle_count = sum(1 for row in raw_rows if row[2] == "[idle]")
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
            source_ref=f"{source_file}:{line_no}",
        )
        for line_no, pid, name, msec, pids_pct, sys_pct, memory in raw_rows
    ]
    return entries, ncpus
