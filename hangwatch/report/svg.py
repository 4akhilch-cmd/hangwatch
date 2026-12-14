"""Inline SVG renderer for the QNX IPC process wait-for graph."""

from __future__ import annotations

import math
from html import escape
from pathlib import Path

from hangwatch.model import Snapshot
from hangwatch.rules.blame import find_root_blockers
from hangwatch.rules.deadlock import build_wait_for_graph, find_cycles

_SVG_WIDTH = 760
_SVG_HEIGHT = 280
_NODE_W = 168
_NODE_H = 48
_RADIUS_X = 240
_RADIUS_Y = 82
_TWO_NODES = 2
_MAX_LABEL_LEN = 18


def _short_name(process_name: str) -> str:
    """Return a compact display label for a process path."""
    base = Path(process_name).name or process_name
    return base if len(base) <= _MAX_LABEL_LEN else f"{base[:15]}..."


def _node_positions(nodes: list[int]) -> dict[int, tuple[float, float]]:
    """Compute non-overlapping node center coordinates."""
    cx = _SVG_WIDTH / 2.0
    cy = _SVG_HEIGHT / 2.0
    count = len(nodes)
    if count == 1:
        return {nodes[0]: (cx, cy)}
    if count == _TWO_NODES:
        return {nodes[0]: (cx - 170.0, cy), nodes[1]: (cx + 170.0, cy)}
    positions: dict[int, tuple[float, float]] = {}
    for idx, pid in enumerate(nodes):
        angle = (2.0 * math.pi * idx / count) - (math.pi / 2.0)
        positions[pid] = (cx + _RADIUS_X * math.cos(angle), cy + _RADIUS_Y * math.sin(angle))
    return positions


def _edge_path(
    src_pos: tuple[float, float],
    dst_pos: tuple[float, float],
    bidirectional: bool,
) -> str:
    """Build an SVG path between two nodes, curved if bidirectional."""
    x1, y1 = src_pos
    x2, y2 = dst_pos
    dx = x2 - x1
    dy = y2 - y1
    dist = math.hypot(dx, dy) or 1.0
    ux, uy = dx / dist, dy / dist
    pad = 92.0
    sx, sy = x1 + ux * pad, y1 + uy * (pad * 0.35)
    ex, ey = x2 - ux * pad, y2 - uy * (pad * 0.35)
    if not bidirectional:
        return f"M {sx:.1f} {sy:.1f} L {ex:.1f} {ey:.1f}"
    mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
    curve = 38.0
    cx, cy = mx - uy * curve, my + ux * curve
    return f"M {sx:.1f} {sy:.1f} Q {cx:.1f} {cy:.1f} {ex:.1f} {ey:.1f}"


def _render_defs() -> str:
    """Return SVG arrow marker definitions for normal and deadlock edges."""
    return (
        "<defs>"
        '<marker id="arrow-normal" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#58a6ff"/></marker>'
        '<marker id="arrow-cycle" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#f85149"/></marker>'
        "</defs>"
    )


def _render_edges(
    graph: dict[int, set[int]],
    positions: dict[int, tuple[float, float]],
    cycle_pids: set[int],
) -> list[str]:
    """Render SVG path elements for all directed wait-for edges."""
    edges: list[str] = []
    for src, dsts in sorted(graph.items()):
        for dst in sorted(dsts):
            in_cycle = src in cycle_pids and dst in cycle_pids
            bidir = src in graph.get(dst, set())
            path_d = _edge_path(positions[src], positions[dst], bidir)
            stroke = "#f85149" if in_cycle else "#58a6ff"
            marker = "url(#arrow-cycle)" if in_cycle else "url(#arrow-normal)"
            width = "3" if in_cycle else "2"
            edges.append(
                f'<path d="{path_d}" fill="none" stroke="{stroke}" '
                f'stroke-width="{width}" marker-end="{marker}"/>'
            )
    return edges


def _render_nodes(
    snapshot: Snapshot,
    nodes: list[int],
    positions: dict[int, tuple[float, float]],
    cycle_pids: set[int],
    root_pids: set[int],
) -> list[str]:
    """Render SVG process boxes with PID, deadlock, and root-blocker badges."""
    items: list[str] = []
    for pid in nodes:
        x, y = positions[pid]
        in_cycle = pid in cycle_pids
        is_root = pid in root_pids and not in_cycle
        fill = "#2d1418" if in_cycle else ("#2b1d12" if is_root else "#1c2128")
        stroke = "#f85149" if in_cycle else ("#f0883e" if is_root else "#3b434d")
        label = escape(_short_name(snapshot.process_name_for_pid(pid)))
        badge = "DEADLOCK" if in_cycle else ("ROOT" if is_root else "IPC")
        items.append(
            f'<g><rect x="{x - _NODE_W / 2:.1f}" y="{y - _NODE_H / 2:.1f}" '
            f'width="{_NODE_W}" height="{_NODE_H}" rx="8" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="2"/>'
            f'<text x="{x:.1f}" y="{y - 4:.1f}" text-anchor="middle" '
            f'fill="#e6edf3" font-size="12" font-weight="600">{label}</text>'
            f'<text x="{x:.1f}" y="{y + 14:.1f}" text-anchor="middle" '
            f'fill="#9eaab7" font-size="11">PID {pid} [{badge}]</text></g>'
        )
    return items


def render_wait_for_svg(snapshot: Snapshot) -> str:
    """Render the process-level IPC wait-for graph as an accessible inline SVG."""
    graph = build_wait_for_graph(snapshot.threads)
    nodes = sorted(set(graph) | {dst for dsts in graph.values() for dst in dsts})
    if not nodes:
        return (
            f'<svg viewBox="0 0 {_SVG_WIDTH} 90" width="100%" role="img" '
            'aria-label="Empty IPC wait-for graph">'
            "<title>IPC Wait-For Graph</title>"
            '<text x="380" y="50" text-anchor="middle" fill="#9eaab7" font-size="14">'
            "No active SEND/REPLY IPC wait-for dependencies in snapshot."
            "</text></svg>"
        )

    cycle_pids = {pid for cycle in find_cycles(graph) for pid in cycle}
    root_pids = find_root_blockers(snapshot)
    positions = _node_positions(nodes)
    parts = [
        f'<svg viewBox="0 0 {_SVG_WIDTH} {_SVG_HEIGHT}" width="100%" role="img" '
        'aria-label="IPC process wait-for graph">',
        "<title>IPC Process Wait-For Graph</title>",
        "<desc>Directed SEND and REPLY dependencies between QNX processes; "
        "deadlock cycles are marked in red and root blockers in amber.</desc>",
        _render_defs(),
        *_render_edges(graph, positions, cycle_pids),
        *_render_nodes(snapshot, nodes, positions, cycle_pids, root_pids),
        "</svg>",
    ]
    return "".join(parts)
