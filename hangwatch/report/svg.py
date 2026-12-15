"""Inline SVG renderer showing only active incident wait-for and starvation subgraphs."""

from __future__ import annotations

from html import escape

from hangwatch.model import Finding, Snapshot
from hangwatch.report.assets import EMPTY_SVG, SVG_DEFS
from hangwatch.report.svg_parts import (
    IncidentPanel,
    NodeBox,
    render_box,
    render_legend,
    thread_box,
    trim_label,
)
from hangwatch.rules.blame import find_root_blockers
from hangwatch.rules.deadlock import build_wait_for_graph
from hangwatch.rules.mutex import resolve_mutex_symbol

_PANEL_W = 340
_PANEL_H = 236
_PANEL_GAP = 16
_MARGIN_X = 16
_MARGIN_Y = 12
_LEGEND_H = 42
_MIN_PAIR = 2


def _ipc_panel(snapshot: Snapshot, finding: Finding) -> IncidentPanel | None:
    """Build an IPC deadlock panel for a 2+ process SEND/REPLY cycle."""
    if len(finding.pids) < _MIN_PAIR:
        return None
    p1, p2 = finding.pids[0], finding.pids[1]
    t1 = next((t for t in snapshot.threads if t.pid == p1 and t.state in {"SEND", "REPLY"}), None)
    t2 = next((t for t in snapshot.threads if t.pid == p2 and t.state in {"SEND", "REPLY"}), None)
    n1 = (
        thread_box(snapshot, t1, "deadlock", "DEADLOCK")
        if t1
        else NodeBox(
            trim_label(snapshot.process_basename_for_pid(p1)),
            f"PID {p1} [DEADLOCK]",
            "deadlock",
            p1,
        )
    )
    n2 = (
        thread_box(snapshot, t2, "deadlock", "DEADLOCK")
        if t2
        else NodeBox(
            trim_label(snapshot.process_basename_for_pid(p2)),
            f"PID {p2} [DEADLOCK]",
            "deadlock",
            p2,
        )
    )
    return IncidentPanel("IPC Deadlock", "#f85149", n1, n2, "MsgSend -> (SEND)", True)


def _mutex_panel(snapshot: Snapshot, finding: Finding) -> IncidentPanel | None:
    """Build a mutex deadlock panel for threads blocked in a MUTEX cycle."""
    mutex_threads = [t for t in snapshot.threads if t.pid in finding.pids and t.state == "MUTEX"]
    if len(mutex_threads) < _MIN_PAIR:
        return None
    n1 = thread_box(snapshot, mutex_threads[0], "deadlock", "DEADLOCK")
    n2 = thread_box(snapshot, mutex_threads[1], "deadlock", "DEADLOCK")
    s1, l1 = resolve_mutex_symbol(mutex_threads[0], snapshot.symbol_binaries)
    s2, l2 = resolve_mutex_symbol(mutex_threads[1], snapshot.symbol_binaries)
    if s1 and s2:
        label = f"{s1} <-> {s2}"
    elif s1 or s2:
        label = s1 or s2 or "waits for mutex"
    elif l1 or l2:
        label = l1 or l2
    else:
        label = "waits for mutex owned by"
    return IncidentPanel("Mutex Deadlock", "#f85149", n1, n2, trim_label(label), True)


def _orphan_panel(snapshot: Snapshot, finding: Finding) -> IncidentPanel | None:
    """Build an orphaned-mutex panel linking blocked waiter -> exited owner tid."""
    waiter = next(
        (t for t in snapshot.threads if t.pid in finding.pids and t.state == "MUTEX"), None
    )
    if waiter is None:
        return None
    proc = snapshot.process_basename_for_pid(waiter.pid)
    sym, loc = resolve_mutex_symbol(waiter, snapshot.symbol_binaries)
    label = sym or loc or waiter.sync_addr or "orphaned mutex"
    owner_tid = waiter.mutex_owner_tid or 0
    n_wait = thread_box(snapshot, waiter, "starved", "ORPHANED")
    n_dead = NodeBox(
        title=trim_label(f"{proc}:tid {owner_tid}"),
        subtitle=f"PID {waiter.pid}:{owner_tid} [EXITED OWNER]",
        kind="deadlock",
        pid=waiter.pid,
    )
    return IncidentPanel("Orphaned Mutex", "#f85149", n_wait, n_dead, trim_label(label), False)


def _starvation_panel(snapshot: Snapshot, finding: Finding) -> IncidentPanel | None:
    """Build a CPU starvation panel linking hog [ROOT] -> starved thread."""
    involved = [t for t in snapshot.threads if t.pid in finding.pids]
    hog = next((t for t in involved if t.state == "RUNNING"), None)
    victim = next((t for t in involved if t.state == "READY" and t.prio > 0), None)
    if hog is None or victim is None:
        return None
    n_hog = thread_box(snapshot, hog, "root", "ROOT")
    n_vic = thread_box(snapshot, victim, "starved", "STARVED")
    label = f"preempts ({hog.prio}{hog.policy} > {victim.prio}{victim.policy})"
    return IncidentPanel("CPU Starvation", "#f0883e", n_hog, n_vic, label, False)


def _inversion_panel(snapshot: Snapshot, finding: Finding) -> IncidentPanel | None:
    """Build a priority-inversion panel linking preemptor [ROOT] -> inverted client."""
    involved = [t for t in snapshot.threads if t.pid in finding.pids]
    preemptor = next((t for t in involved if t.state == "RUNNING"), None)
    client = next((t for t in involved if t.state in {"SEND", "REPLY", "MUTEX"}), None)
    if preemptor is None or client is None:
        return None
    n_pre = thread_box(snapshot, preemptor, "root", "ROOT")
    n_cli = thread_box(snapshot, client, "deadlock", "INVERTED")
    label = f"preempts server of {client.prio}{client.policy}"
    return IncidentPanel("Priority Inversion", "#f85149", n_pre, n_cli, label, False)


def _hostage_panel(snapshot: Snapshot, finding: Finding) -> IncidentPanel | None:
    """Build a hostage panel linking blocked client -> STOPPED server [ROOT]."""
    involved = [t for t in snapshot.threads if t.pid in finding.pids]
    client = next((t for t in involved if t.state in {"SEND", "REPLY"}), None)
    server = next((t for t in involved if t.state == "STOPPED"), None)
    if client is None or server is None:
        return None
    n_cli = thread_box(snapshot, client, "starved", "HOSTAGE")
    n_srv = thread_box(snapshot, server, "deadlock", "STOPPED")
    return IncidentPanel(
        "Hostage Client", "#f85149", n_cli, n_srv, f"{client.state} -> STOPPED", False
    )


def _blame_fallback_panel(snapshot: Snapshot) -> IncidentPanel | None:
    """Fallback panel for direct blame-chain unit tests without findings."""
    graph = build_wait_for_graph(snapshot.threads)
    roots = find_root_blockers(snapshot)
    if not graph or not roots:
        return None
    root_pid = sorted(roots)[0]
    src_pid = next((src for src in sorted(graph) if src != root_pid), root_pid)
    n_src = NodeBox(
        trim_label(snapshot.process_basename_for_pid(src_pid)),
        f"PID {src_pid} [BLOCKED]",
        "starved",
        src_pid,
    )
    n_root = NodeBox(
        trim_label(snapshot.process_basename_for_pid(root_pid)),
        f"PID {root_pid} [ROOT]",
        "root",
        root_pid,
    )
    return IncidentPanel("Blame Chain", "#58a6ff", n_src, n_root, "MsgSend -> (SEND)", False)


def _collect_panels(snapshot: Snapshot, findings: list[Finding] | None) -> list[IncidentPanel]:
    """Convert active incident findings into side-by-side SVG panels."""
    if findings is None:
        fallback = _blame_fallback_panel(snapshot)
        return [fallback] if fallback else []
    builders = {
        "deadlock": _ipc_panel,
        "mutex_deadlock": _mutex_panel,
        "orphaned_mutex": _orphan_panel,
        "priority_inversion": _inversion_panel,
        "hostage": _hostage_panel,
        "starvation": _starvation_panel,
    }
    panels: list[IncidentPanel] = []
    for finding in findings:
        builder = builders.get(finding.rule_id)
        if builder is not None:
            panel = builder(snapshot, finding)
            if panel is not None:
                panels.append(panel)
    return panels


def _render_panel(x0: float, y0: float, panel: IncidentPanel) -> str:
    """Render a single incident panel with caption, nodes, and labeled edges."""
    cx = x0 + _PANEL_W / 2.0
    top_y, bot_y = y0 + 66.0, y0 + 194.0
    mid_y = (top_y + bot_y) / 2.0
    marker = (
        "url(#arr-red)"
        if panel.accent == "#f85149"
        else ("url(#arr-amber)" if panel.accent == "#f0883e" else "url(#arr-blue)")
    )
    accent_css = (
        "var(--orange, #E8590C)"
        if panel.accent in {"#f85149", "#f0883e"}
        else "var(--ink-60, #6B6A66)"
    )
    if panel.bidirectional:
        edges = (
            f'<path d="M {cx - 58:.1f} {top_y + 22:.1f} Q {cx - 92:.1f} {mid_y:.1f} '
            f'{cx - 58:.1f} {bot_y - 22:.1f}" fill="none" stroke="{accent_css}" '
            f'stroke-width="2.2" marker-end="{marker}"/>'
            f'<path d="M {cx + 58:.1f} {bot_y - 22:.1f} Q {cx + 92:.1f} {mid_y:.1f} '
            f'{cx + 58:.1f} {top_y + 22:.1f}" fill="none" stroke="{accent_css}" '
            f'stroke-width="2.2" marker-end="{marker}"/>'
        )
    else:
        edges = (
            f'<line x1="{cx:.1f}" y1="{top_y + 22:.1f}" x2="{cx:.1f}" y2="{bot_y - 24:.1f}" '
            f'stroke="{accent_css}" stroke-width="2.2" marker-end="{marker}"/>'
        )
    return (
        f'<g><rect x="{x0:.1f}" y="{y0:.1f}" width="{_PANEL_W}" height="{_PANEL_H}" rx="2" '
        f'fill="var(--paper, #F4F1EA)" stroke="var(--rule, #D5D2C8)" stroke-width="1.2"/>'
        f'<text x="{cx:.1f}" y="{y0 + 22:.1f}" text-anchor="middle" fill="{accent_css}" '
        f'font-family="var(--font-head, sans-serif)" font-size="12.5" font-weight="700" '
        f'letter-spacing="0.08em" style="text-transform:uppercase">{escape(panel.caption)}</text>'
        f"{edges}"
        f'<rect x="{cx - 98:.1f}" y="{mid_y - 11:.1f}" width="196" height="22" rx="1" '
        f'fill="var(--sheet, #FAF8F3)" stroke="var(--ink-30, #B8B5AC)" stroke-width="1"/>'
        f'<text x="{cx:.1f}" y="{mid_y + 4:.1f}" text-anchor="middle" '
        f'fill="var(--ink, #1B1B1B)" font-family="var(--font-mono, monospace)" '
        f'font-size="10.5" font-weight="700">{escape(panel.edge_label)}</text>'
        f"{render_box(cx, top_y, panel.top)}"
        f"{render_box(cx, bot_y, panel.bottom)}</g>"
    )


def render_wait_for_svg(snapshot: Snapshot, findings: list[Finding] | None = None) -> str:
    """Render incident-only wait-for and starvation subgraphs as an accessible inline SVG."""
    panels = _collect_panels(snapshot, findings)
    if not panels:
        return EMPTY_SVG
    panels_w = len(panels) * _PANEL_W + (len(panels) - 1) * _PANEL_GAP
    total_w = max(660, _MARGIN_X * 2 + panels_w)
    start_x = (total_w - panels_w) / 2.0
    total_h = _MARGIN_Y * 2 + _PANEL_H + _LEGEND_H
    parts = [
        f'<svg viewBox="0 0 {total_w} {total_h}" width="100%" '
        f'style="max-width:{total_w}px;display:block;margin:0 auto" role="img" '
        'aria-label="Incident wait-for and starvation graph">',
        "<title>Incident Wait-For Graph</title>",
        "<desc>Active IPC deadlock, mutex deadlock, priority inversion, and starvation.</desc>",
        SVG_DEFS,
    ]
    for idx, panel in enumerate(panels):
        x0 = start_x + idx * (_PANEL_W + _PANEL_GAP)
        parts.append(_render_panel(x0, _MARGIN_Y, panel))
    parts.append(render_legend(total_w, _MARGIN_Y + _PANEL_H + 8))
    parts.append("</svg>")
    return "".join(parts)
