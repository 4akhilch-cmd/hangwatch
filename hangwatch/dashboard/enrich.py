"""Frame post-processing: ELF mutex symbol resolution, persistence debounce, and CPU sorting."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

from hangwatch.parsers.elf import symbol_at

_OBJ_OFF_RE = re.compile(r"^([A-Za-z0-9_.-]+)\+(0x[0-9a-fA-F]+)$")
_MAX_CPU_ROWS = 4


def load_binaries_map(binaries_dir: Path | None) -> dict[str, Path]:
    """Map binary basenames to files inside ``binaries_dir`` if it exists."""
    if binaries_dir is None or not binaries_dir.is_dir():
        return {}
    return {p.name: p for p in binaries_dir.iterdir() if p.is_file()}


def _resolve_offset_label(label: str, binaries: dict[str, Path]) -> tuple[str, str]:
    """Resolve ``obj+0xHEX`` to ``(symbol_name, raw_label)`` using ``binaries``."""
    match = _OBJ_OFF_RE.match(label.strip())
    if not match:
        return ("", label)
    obj, hex_off = match.group(1), match.group(2)
    binary = binaries.get(obj)
    if binary is None:
        return ("", label)
    try:
        offset = int(hex_off, 16)
    except ValueError:
        return ("", label)
    sym = symbol_at(binary, offset)
    return (sym or "", label)


def _rewrite_finding_symbols(finding: dict[str, Any], replacements: dict[str, str]) -> None:
    """Replace raw ``obj+0xHEX`` strings with ``sym (obj+0xHEX)`` in finding text."""
    for raw, sym in replacements.items():
        decorated = f"{sym} ({raw})"
        for key in ("title", "explanation", "root_blocker"):
            val = finding.get(key)
            if isinstance(val, str) and raw in val and decorated not in val:
                finding[key] = val.replace(raw, decorated)
        ev = finding.get("evidence")
        if isinstance(ev, list):
            finding["evidence"] = [
                line.replace(raw, decorated)
                if isinstance(line, str) and raw in line and decorated not in line
                else line
                for line in ev
            ]


def sort_and_filter_cpu(
    cpu_rows: list[dict[str, Any]], limit: int = _MAX_CPU_ROWS
) -> list[dict[str, Any]]:
    """Sort CPU entries by load descending, drop 0% rows, and return top ``limit``."""
    active = [
        c
        for c in cpu_rows
        if float(c.get("sys_pct", 0.0)) > 0.0 or float(c.get("cpu_equiv", 0.0)) > 0.0
    ]
    active.sort(
        key=lambda c: (float(c.get("sys_pct", 0.0)), float(c.get("cpu_equiv", 0.0))),
        reverse=True,
    )
    return active[:limit]


def enrich_frames_with_symbols(
    frames: list[dict[str, Any]], binaries_dir: Path | None
) -> list[dict[str, Any]]:
    """Resolve ``mutex_demo+0x2008`` offsets to ELF symbols and filter/sort CPU rows."""
    binaries = load_binaries_map(binaries_dir)
    out: list[dict[str, Any]] = []
    for raw_frame in frames:
        frame = copy.deepcopy(raw_frame)
        replacements: dict[str, str] = {}
        for thread in frame.get("threads", []):
            mname = str(thread.get("mutex_name", "") or "")
            existing_sym = str(thread.get("mutex_symbol", "") or "")
            existing_raw = str(thread.get("mutex_raw", "") or "")
            if existing_sym:
                continue
            sym, raw = _resolve_offset_label(mname, binaries)
            if sym:
                thread["mutex_symbol"] = sym
                thread["mutex_raw"] = raw
                thread["mutex_name"] = sym
                replacements[raw] = sym
            else:
                thread["mutex_symbol"] = ""
                thread["mutex_raw"] = existing_raw or mname
        if replacements:
            for finding in frame.get("findings", []):
                _rewrite_finding_symbols(finding, replacements)
        frame["cpu"] = sort_and_filter_cpu(frame.get("cpu", []))
        out.append(frame)
    return out


def _update_debounce_state(
    cur_by_rule: dict[str, dict[str, Any]],
    seen_streak: dict[str, int],
    miss_streak: dict[str, int],
    active: dict[str, dict[str, Any]],
    thresholds: tuple[int, int],
) -> None:
    """Update confirmation and clear streaks for one frame's findings."""
    confirm, clear = thresholds
    for rid, finding in cur_by_rule.items():
        seen_streak[rid] = seen_streak.get(rid, 0) + 1
        miss_streak[rid] = 0
        if seen_streak[rid] >= confirm or rid in active:
            active[rid] = finding
    for rid in list(active):
        if rid not in cur_by_rule:
            seen_streak[rid] = 0
            miss_streak[rid] = miss_streak.get(rid, 0) + 1
            if miss_streak[rid] >= clear:
                del active[rid]
    for rid in list(seen_streak):
        if rid not in cur_by_rule and rid not in active:
            seen_streak[rid] = 0


def debounce_frames(
    frames: list[dict[str, Any]], confirm: int = 2, clear: int = 2
) -> list[dict[str, Any]]:
    """Apply consecutive-frame persistence so single-poll drops never flap the gate."""
    if len(frames) <= confirm:
        return copy.deepcopy(frames)
    seen_streak: dict[str, int] = {}
    miss_streak: dict[str, int] = {}
    active: dict[str, dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for raw_frame in frames:
        frame = copy.deepcopy(raw_frame)
        cur_by_rule = {str(f["rule_id"]): f for f in frame.get("findings", []) if f.get("rule_id")}
        _update_debounce_state(cur_by_rule, seen_streak, miss_streak, active, (confirm, clear))
        debounced = list(active.values())
        crit = sum(1 for f in debounced if f.get("severity") == "critical")
        high = sum(1 for f in debounced if f.get("severity") == "high")
        frame["findings"] = debounced
        frame["gate"] = {
            "status": "BLOCKED" if (crit + high) > 0 else "PASS",
            "critical": crit,
            "high": high,
        }
        out.append(frame)
    return out
