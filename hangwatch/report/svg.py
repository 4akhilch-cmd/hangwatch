"""Inline SVG renderer showing only active incident wait-for and starvation subgraphs."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path

from hangwatch.model import Finding, Snapshot, Thread
from hangwatch.rules.blame import find_root_blockers
from hangwatch.rules.deadlock import build_wait_for_graph

_PANEL_W = 340
_PANEL_H = 236
_PANEL_GAP = 16
_MARGIN_X = 16
_MARGIN_Y = 12
_LEGEND_H = 42
_NODE_W = 280
_NODE_H = 44
_MAX_LABEL_LEN = 30
_MAX_SUB_LEN = 40


@dataclass(frozen=True)
class _NodeBox:
    """Single node rendered inside an incident panel."""

    title: str
    subtitle: str
    kind: str  # "deadlock" | "root" | "starved"


@dataclass(frozen=True)
class _IncidentPanel:
    """Self-contained incident card rendered side by side in the hero SVG."""

    caption: str
    accent: str
    top: _NodeBox
    bottom: _NodeBox
    edge_label: str
    bidirectional: bool


def _trim(text: str, limit: int = _MAX_LABEL_LEN) -> str:
    """Truncate long node labels cleanly."""
    return text if len(text) <= limit else f"{text[: limit - 3]}..."


def _proc_short(name: str) -> str:
    """Return basename of a process path."""
    return Path(name).name or name


def _thread_box(snapshot: Snapshot, thread: Thread, kind: str, badge: str) -> _NodeBox:
    """Build a display box for a specific thread."""
    proc = _proc_short(thread.process_name or snapshot.process_basename_for_pid(thread.pid))
    title = f"{proc}:{thread.thread_name}" if thread.thread_name else proc
    sub = f"PID {thread.pid}:{thread.tid} {thread.prio}{thread.policy} {thread.state} [{badge}]"
    return _NodeBox(title=_trim(title), subtitle=_trim(sub, _MAX_SUB_LEN), kind=kind)


_MIN_PAIR = 2


def _ipc_panel(snapshot: Snapshot, finding: Finding) -> _IncidentPanel | None:
    """Build an IPC deadlock panel for a 2+ process SEND/REPLY cycle."""
    if len(finding.pids) < _MIN_PAIR:
        return None
    p1, p2 = finding.pids[0], finding.pids[1]
    t1 = next((t for t in snapshot.threads if t.pid == p1 and t.state in {"SEND", "REPLY"}), None)
    t2 = next((t for t in snapshot.threads if t.pid == p2 and t.state in {"SEND", "REPLY"}), None)
    n1 = (
        _thread_box(snapshot, t1, "deadlock", "DEADLOCK")
        if t1
        else _NodeBox(
            _trim(snapshot.process_basename_for_pid(p1)), f"PID {p1} [DEADLOCK]", "deadlock"
        )
    )
    n2 = (
        _thread_box(snapshot, t2, "deadlock", "DEADLOCK")
        if t2
        else _NodeBox(
            _trim(snapshot.process_basename_for_pid(p2)), f"PID {p2} [DEADLOCK]", "deadlock"
        )
    )
    return _IncidentPanel("IPC Deadlock", "#f85149", n1, n2, "MsgSend -> (SEND)", True)


def _mutex_panel(snapshot: Snapshot, finding: Finding) -> _IncidentPanel | None:
    """Build a mutex deadlock panel for threads blocked in a MUTEX cycle."""
    mutex_threads = [t for t in snapshot.threads if t.pid in finding.pids and t.state == "MUTEX"]
    if len(mutex_threads) < _MIN_PAIR:
        return None
    n1 = _thread_box(snapshot, mutex_threads[0], "deadlock", "DEADLOCK")
    n2 = _thread_box(snapshot, mutex_threads[1], "deadlock", "DEADLOCK")
    return _IncidentPanel("Mutex Deadlock", "#f85149", n1, n2, "waits for mutex owned by", True)


def _starvation_panel(snapshot: Snapshot, finding: Finding) -> _IncidentPanel | None:
    """Build a CPU starvation panel linking hog [ROOT] -> starved thread."""
    involved = [t for t in snapshot.threads if t.pid in finding.pids]
    hog = next((t for t in involved if t.state == "RUNNING"), None)
    victim = next((t for t in involved if t.state == "READY" and t.prio > 0), None)
    if hog is None or victim is None:
        return None
    n_hog = _thread_box(snapshot, hog, "root", "ROOT")
    n_vic = _thread_box(snapshot, victim, "starved", "STARVED")
    label = f"preempts ({hog.prio}{hog.policy} > {victim.prio}{victim.policy})"
    return _IncidentPanel("CPU Starvation", "#f0883e", n_hog, n_vic, label, False)


def _blame_fallback_panel(snapshot: Snapshot) -> _IncidentPanel | None:
    """Fallback panel for direct blame-chain unit tests without findings."""
    graph = build_wait_for_graph(snapshot.threads)
    roots = find_root_blockers(snapshot)
    if not graph or not roots:
        return None
    root_pid = sorted(roots)[0]
    src_pid = next((src for src in sorted(graph) if src != root_pid), root_pid)
    n_src = _NodeBox(
        _trim(snapshot.process_basename_for_pid(src_pid)), f"PID {src_pid} [BLOCKED]", "starved"
    )
    n_root = _NodeBox(
        _trim(snapshot.process_basename_for_pid(root_pid)), f"PID {root_pid} [ROOT]", "root"
    )
    return _IncidentPanel("Blame Chain", "#58a6ff", n_src, n_root, "MsgSend -> (SEND)", False)


def _collect_panels(snapshot: Snapshot, findings: list[Finding] | None) -> list[_IncidentPanel]:
    """Convert active incident findings into side-by-side SVG panels."""
    if findings is None:
        fallback = _blame_fallback_panel(snapshot)
        return [fallback] if fallback else []
    panels: list[_IncidentPanel] = []
    for finding in findings:
        panel: _IncidentPanel | None = None
        if finding.rule_id == "deadlock":
            panel = _ipc_panel(snapshot, finding)
        elif finding.rule_id == "mutex_deadlock":
            panel = _mutex_panel(snapshot, finding)
        elif finding.rule_id == "starvation":
            panel = _starvation_panel(snapshot, finding)
        if panel is not None:
            panels.append(panel)
    return panels


def _render_defs() -> str:
    """Return SVG arrow marker definitions."""
    return (
        "<defs>"
        '<marker id="arr-red" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#f85149"/></marker>'
        '<marker id="arr-amber" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#f0883e"/></marker>'
        '<marker id="arr-blue" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#58a6ff"/></marker>'
        "</defs>"
    )


def _render_box(cx: float, cy: float, box: _NodeBox) -> str:
    """Render one rounded node box centered at ``(cx, cy)``."""
    colors = {
        "deadlock": ("#2d1418", "#f85149"),
        "root": ("#2b1d12", "#f0883e"),
        "starved": ("#17202e", "#58a6ff"),
    }
    fill, stroke = colors.get(box.kind, ("#1c2128", "#3b434d"))
    return (
        f'<rect x="{cx - _NODE_W / 2:.1f}" y="{cy - _NODE_H / 2:.1f}" '
        f'width="{_NODE_W}" height="{_NODE_H}" rx="7" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="2"/>'
        f'<text x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle" '
        f'fill="#e6edf3" font-size="12" font-weight="600">{escape(box.title)}</text>'
        f'<text x="{cx:.1f}" y="{cy + 13:.1f}" text-anchor="middle" '
        f'fill="#9eaab7" font-size="10.5">{escape(box.subtitle)}</text>'
    )


def _render_panel(x0: float, y0: float, panel: _IncidentPanel) -> str:
    """Render a single incident panel with caption, nodes, and labeled edges."""
    cx = x0 + _PANEL_W / 2.0
    top_y = y0 + 66.0
    bot_y = y0 + 194.0
    mid_y = (top_y + bot_y) / 2.0
    marker = (
        "url(#arr-red)"
        if panel.accent == "#f85149"
        else ("url(#arr-amber)" if panel.accent == "#f0883e" else "url(#arr-blue)")
    )
    if panel.bidirectional:
        edges = (
            f'<path d="M {cx - 58:.1f} {top_y + 22:.1f} Q {cx - 92:.1f} {mid_y:.1f} '
            f'{cx - 58:.1f} {bot_y - 22:.1f}" fill="none" stroke="{panel.accent}" '
            f'stroke-width="2.4" marker-end="{marker}"/>'
            f'<path d="M {cx + 58:.1f} {bot_y - 22:.1f} Q {cx + 92:.1f} {mid_y:.1f} '
            f'{cx + 58:.1f} {top_y + 22:.1f}" fill="none" stroke="{panel.accent}" '
            f'stroke-width="2.4" marker-end="{marker}"/>'
        )
    else:
        edges = (
            f'<line x1="{cx:.1f}" y1="{top_y + 22:.1f}" x2="{cx:.1f}" y2="{bot_y - 24:.1f}" '
            f'stroke="{panel.accent}" stroke-width="2.4" marker-end="{marker}"/>'
        )
    return (
        f'<g><rect x="{x0:.1f}" y="{y0:.1f}" width="{_PANEL_W}" height="{_PANEL_H}" rx="10" '
        f'fill="#12171e" stroke="#30363d" stroke-width="1.5"/>'
        f'<text x="{cx:.1f}" y="{y0 + 24:.1f}" text-anchor="middle" fill="{panel.accent}" '
        f'font-size="13" font-weight="700">{escape(panel.caption)}</text>'
        f"{edges}"
        f'<rect x="{cx - 94:.1f}" y="{mid_y - 11:.1f}" width="188" height="22" rx="4" '
        f'fill="#0d1117" stroke="#30363d" stroke-width="1"/>'
        f'<text x="{cx:.1f}" y="{mid_y + 4:.1f}" text-anchor="middle" fill="#e6edf3" '
        f'font-size="10.5">{escape(panel.edge_label)}</text>'
        f"{_render_box(cx, top_y, panel.top)}"
        f"{_render_box(cx, bot_y, panel.bottom)}</g>"
    )


def _render_legend(total_w: float, y: float) -> str:
    """Render a compact horizontal legend bar at the bottom of the SVG."""
    items = [
        ("#f85149", "Deadlock cycle (IPC / Mutex)"),
        ("#f0883e", "Root blocker / CPU hog [ROOT]"),
        ("#58a6ff", "Starved / Blocked thread"),
    ]
    step = total_w / len(items)
    parts = [f'<g transform="translate(0,{y:.1f})">']
    for idx, (color, label) in enumerate(items):
        lx = 24.0 + idx * step
        parts.append(
            f'<rect x="{lx:.1f}" y="8" width="12" height="12" rx="3" fill="{color}"/>'
            f'<text x="{lx + 18:.1f}" y="18" fill="#9eaab7" font-size="11.5">{escape(label)}</text>'
        )
    parts.append("</g>")
    return "".join(parts)


def render_wait_for_svg(snapshot: Snapshot, findings: list[Finding] | None = None) -> str:
    """Render incident-only wait-for and starvation subgraphs as an accessible inline SVG."""
    panels = _collect_panels(snapshot, findings)
    if not panels:
        return (
            '<svg viewBox="0 0 760 84" width="100%" role="img" '
            'aria-label="No active hang incidents">'
            "<title>Incident Wait-For Graph</title>"
            '<text x="380" y="47" text-anchor="middle" fill="#3fb950" font-size="14" '
            'font-weight="600">No active deadlock, mutex cycle, or thread starvation incidents.'
            "</text></svg>"
        )
    total_w = _MARGIN_X * 2 + len(panels) * _PANEL_W + (len(panels) - 1) * _PANEL_GAP
    total_h = _MARGIN_Y * 2 + _PANEL_H + _LEGEND_H
    parts = [
        f'<svg viewBox="0 0 {total_w} {total_h}" width="100%" role="img" '
        'aria-label="Incident wait-for and starvation graph">',
        "<title>Incident Wait-For Graph</title>",
        "<desc>Active IPC deadlock, mutex deadlock, and CPU starvation incidents only.</desc>",
        _render_defs(),
    ]
    for idx, panel in enumerate(panels):
        x0 = _MARGIN_X + idx * (_PANEL_W + _PANEL_GAP)
        parts.append(_render_panel(x0, _MARGIN_Y, panel))
    parts.append(_render_legend(total_w, _MARGIN_Y + _PANEL_H + 8))
    parts.append("</svg>")
    return "".join(parts)
