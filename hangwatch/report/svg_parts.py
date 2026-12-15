"""Low-level SVG node box and legend rendering primitives for Hangwatch."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path

from hangwatch.model import Snapshot, Thread

_NODE_W = 284
_NODE_H = 48
_MAX_LABEL_LEN = 30
_MAX_SUB_LEN = 40


@dataclass(frozen=True)
class NodeBox:
    """Single node rendered inside an incident panel."""

    title: str
    subtitle: str
    kind: str  # "deadlock" | "root" | "starved"
    pid: int = 0


@dataclass(frozen=True)
class IncidentPanel:
    """Self-contained incident card rendered side by side in the hero SVG."""

    caption: str
    accent: str
    top: NodeBox
    bottom: NodeBox
    edge_label: str
    bidirectional: bool


def trim_label(text: str, limit: int = _MAX_LABEL_LEN) -> str:
    """Truncate long node labels cleanly."""
    return text if len(text) <= limit else f"{text[: limit - 3]}..."


def thread_box(snapshot: Snapshot, thread: Thread, kind: str, badge: str) -> NodeBox:
    """Build a display box for a specific thread."""
    raw_proc = thread.process_name or snapshot.process_basename_for_pid(thread.pid)
    proc = Path(raw_proc).name or raw_proc
    title = f"{proc}:{thread.thread_name}" if thread.thread_name else proc
    sub = f"PID {thread.pid}:{thread.tid} {thread.prio}{thread.policy} {thread.state} [{badge}]"
    return NodeBox(
        title=trim_label(title), subtitle=trim_label(sub, _MAX_SUB_LEN), kind=kind, pid=thread.pid
    )


def render_box(cx: float, cy: float, box: NodeBox) -> str:
    """Render one clickable, keyboard-accessible node box centered at ``(cx, cy)``."""
    is_crit = box.kind in {"deadlock", "root"}
    is_exited = "EXITED OWNER" in box.subtitle
    is_stopped = "[STOPPED]" in box.subtitle
    fill = "url(#hw-hatch)" if is_stopped else "var(--bg, #FFFFFF)"
    stroke = "var(--crit, #DC2626)" if is_crit else "var(--border, #E4E7EC)"
    dash = ' stroke-dasharray="6 4"' if is_exited else ""
    pid = box.pid
    body = (
        f'<rect x="{cx - _NODE_W / 2:.1f}" y="{cy - _NODE_H / 2:.1f}" '
        f'width="{_NODE_W}" height="{_NODE_H}" rx="10" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="1.8"{dash}/>'
        f'<text x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle" '
        f'fill="var(--text, #0F172A)" font-family="var(--font-sans, sans-serif)" '
        f'font-size="13" font-weight="600">{escape(box.title)}</text>'
        f'<text x="{cx:.1f}" y="{cy + 14:.1f}" text-anchor="middle" '
        f'fill="var(--muted, #475569)" font-family="var(--font-mono, monospace)" '
        f'font-size="10.5">{escape(box.subtitle)}</text>'
    )
    return (
        f'<a href="#thread-table" tabindex="0" role="button" data-pid="{pid}" '
        f'aria-label="Filter tables to PID {pid}" '
        f"onclick=\"filterByPid('{pid}');return false;\" "
        f"onkeydown=\"if(event.key==='Enter'||event.key===' '){{filterByPid('{pid}');"
        f'event.preventDefault();}}">{body}</a>'
    )


def render_legend(total_w: float, y: float) -> str:
    """Render a compact horizontal legend bar at the bottom of the SVG."""
    items = [
        ("var(--crit, #DC2626)", "Deadlock / Inversion / Orphan"),
        ("var(--warn, #B45309)", "Waiting / Starved / Blocked"),
        ("var(--ok, #15803D)", "Running / Nominal"),
    ]
    step = total_w / len(items)
    parts = [f'<g transform="translate(0,{y:.1f})">']
    for idx, (color, label) in enumerate(items):
        lx = 24.0 + idx * step
        parts.append(
            f'<circle cx="{lx + 5:.1f}" cy="13" r="4.5" fill="{color}"/>'
            f'<text x="{lx + 16:.1f}" y="17" fill="var(--muted, #475569)" '
            f'font-family="var(--font-sans, sans-serif)" font-size="12">{escape(label)}</text>'
        )
    parts.append("</g>")
    return "".join(parts)
