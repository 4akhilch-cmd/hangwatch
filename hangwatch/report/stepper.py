"""Multi-snapshot stepper and thread-row HTML helpers for offline browser replay."""

from __future__ import annotations

import json
from dataclasses import replace
from html import escape

from hangwatch.model import Finding, Snapshot, Thread
from hangwatch.report.svg import render_wait_for_svg

_MIN_STEPPER_FRAMES = 2


def thread_rows_html(threads: list[Thread], involved_pids: set[int]) -> str:
    """Render HTML ``<tr>`` rows for a list of threads."""
    rows: list[str] = []
    for t in threads:
        is_inv = t.pid in involved_pids
        row_cls = ' class="involved"' if is_inv else ""
        flag = '<span class="badge b-involved">INVOLVED</span>' if is_inv else ""
        rows.append(
            f"<tr{row_cls}><td>{t.pid}</td><td>{t.tid}</td>"
            f"<td>{flag}{escape(t.process_name)}</td><td>{escape(t.thread_name)}</td>"
            f"<td>{t.prio}{escape(t.policy)}</td><td>{escape(t.state)}</td>"
            f"<td>{escape(t.blocked_raw)}</td></tr>"
        )
    return "".join(rows)


def render_stepper(
    snapshot: Snapshot,
    findings: list[Finding],
    involved_pids: set[int],
) -> tuple[str, str]:
    """Build snapshot stepper buttons and embedded JSON frames when >= 2 frames exist."""
    frames = snapshot.thread_snapshots
    if len(frames) < _MIN_STEPPER_FRAMES:
        return "", ""
    payload = [
        {
            "svg": render_wait_for_svg(replace(snapshot, threads=frame), findings),
            "rows_html": thread_rows_html(frame, involved_pids),
        }
        for frame in frames
    ]
    last = len(frames) - 1
    buttons = "".join(
        f'<button class="btn step-btn{" btn-active" if i == last else ""}" '
        f'aria-pressed="{"true" if i == last else "false"}" '
        f'onclick="selectFrame({i})">Snapshot {i + 1}/{len(frames)}</button>'
        for i in range(len(frames))
    )
    bar = f'<div class="stepper" role="group" aria-label="Snapshot replay">{buttons}</div>'
    safe_json = json.dumps(payload).replace("</", "<\\/")
    data_script = f'<script id="hw-frames" type="application/json">{safe_json}</script>'
    return bar, data_script
