"""Parser for QNX ``pidin info`` output."""

from __future__ import annotations

import re

from hangwatch.model import SystemInfo

_CPU_RE = re.compile(r"CPU:(\S+)")
_RELEASE_RE = re.compile(r"Release:(\S+)")
_FREEMEM_RE = re.compile(r"FreeMem:(\S+)")
_BOOTTIME_RE = re.compile(r"BootTime:(.+)$")
_PROC_RE = re.compile(r"^Processor\d+:")


def _extract(pattern: re.Pattern[str], text: str) -> str:
    """Return the first captured group for ``pattern`` or empty string."""
    match = pattern.search(text)
    return match.group(1).strip() if match else ""


def parse_pidin_info(text: str) -> SystemInfo:
    """Parse ``pidin info`` output into a :class:`SystemInfo` record."""
    cpu = ""
    release = ""
    freemem = ""
    boottime = ""
    proc_count = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("CPU:"):
            cpu = _extract(_CPU_RE, stripped)
            release = _extract(_RELEASE_RE, stripped)
            freemem = _extract(_FREEMEM_RE, stripped)
            boottime = _extract(_BOOTTIME_RE, stripped)
        elif _PROC_RE.match(stripped):
            proc_count += 1
    return SystemInfo(
        cpu=cpu,
        release=release,
        freemem=freemem,
        boottime=boottime,
        ncpus=proc_count if proc_count > 0 else 1,
    )
