"""Low-level SVG node box and legend rendering primitives for Hangwatch."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

_NODE_W = 280
_NODE_H = 44


@dataclass(frozen=True)
class NodeBox:
    """Single node rendered inside an incident panel."""

    title: str
    subtitle: str
    kind: str  # "deadlock" | "root" | "starved"
    pid: int = 0


def render_box(cx: float, cy: float, box: NodeBox) -> str:
    """Render one clickable, keyboard-accessible node box centered at ``(cx, cy)``."""
    colors = {
        "deadlock": ("#2d1418", "#f85149"),
        "root": ("#2b1d12", "#f0883e"),
        "starved": ("#17202e", "#58a6ff"),
    }
    fill, stroke = colors.get(box.kind, ("#1c2128", "#3b434d"))
    pid = box.pid
    body = (
        f'<rect x="{cx - _NODE_W / 2:.1f}" y="{cy - _NODE_H / 2:.1f}" '
        f'width="{_NODE_W}" height="{_NODE_H}" rx="7" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="2"/>'
        f'<text x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle" '
        f'fill="#e6edf3" font-size="12" font-weight="600">{escape(box.title)}</text>'
        f'<text x="{cx:.1f}" y="{cy + 13:.1f}" text-anchor="middle" '
        f'fill="#9eaab7" font-size="10.5">{escape(box.subtitle)}</text>'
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
        ("#f85149", "Deadlock / Inversion"),
        ("#f0883e", "Root blocker / Hog [ROOT]"),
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
