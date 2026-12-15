"""Build-time isometric SVG hero built strictly from ``samples/incident_bugs/pidin_1.txt``."""

from __future__ import annotations

import math
from dataclasses import dataclass
from html import escape
from pathlib import Path

from hangwatch.parsers.pidin import parse_pidin

ROOT = Path(__file__).resolve().parent.parent
PIDIN_PATH = ROOT / "samples" / "incident_bugs" / "pidin_1.txt"

_COS30 = math.cos(math.radians(30))
_SIN30 = 0.5
_STEP = 68.0
_ORIGIN_X = 520.0
_ORIGIN_Y = 128.0
_HALF_W = 24.0
_MAX_PROCS = 24
_IPC_PEER2_PID = 729104
_MIN_LABEL_THREADS = 2


@dataclass(frozen=True)
class IsoBlock:
    """One real QNX 8.0 process placed on the isometric plane."""

    pid: int
    name: str
    threads: int
    gx: int
    gy: int
    hung: bool


def _iso(gx: float, gy: float, gz: float = 0.0) -> tuple[float, float]:
    """Project 3D grid coordinates to 2D isometric SVG coordinates."""
    x = _ORIGIN_X + (gx - gy) * _COS30 * _STEP
    y = _ORIGIN_Y + (gx + gy) * _SIN30 * _STEP - gz
    return (x, y)


def load_real_blocks(pidin_path: Path = PIDIN_PATH) -> list[IsoBlock]:
    """Parse real processes from ``pidin_1.txt`` and place them on a 6x4 isometric grid."""
    threads = parse_pidin(pidin_path.read_text(encoding="utf-8"))
    by_pid: dict[int, tuple[str, int]] = {}
    for th in threads:
        name = Path(th.process_name).name or th.process_name
        prev_name, count = by_pid.get(th.pid, (name, 0))
        by_pid[th.pid] = (prev_name, count + 1)

    # Fixed focal slots for key processes so wait edges are clean and never cross awkwardly
    pinned: dict[int, tuple[int, int]] = {
        1: (0, 0),  # procnto-smp-instr
        884763: (1, 0),  # pidin -> procnto
        163853: (0, 2),  # io-sock
        868371: (1, 2),  # sshd-session -> io-sock
        49157: (0, 3),  # devc-ser8250
        57351: (1, 3),  # ksh -> devc-ser8250
        729103: (3, 1),  # deadlock_demo A
        729104: (4, 1),  # deadlock_demo B
        729109: (3, 2),  # mutex_demo (stats_lock / cfg_lock)
        729110: (4, 2),  # hog_demo
        421890: (2, 1),  # hangwatchd
    }
    pinned_items = [(pid, *by_pid[pid]) for pid in pinned if pid in by_pid]
    rest_items = [
        (pid, name, count)
        for pid, (name, count) in by_pid.items()
        if pid not in pinned and name != "sshd-session"
    ]
    kept = (pinned_items + rest_items)[:_MAX_PROCS]
    used = set(pinned.values())
    free_slots = [(gx, gy) for gy in range(4) for gx in range(6) if (gx, gy) not in used]
    blocks: list[IsoBlock] = []
    free_idx = 0
    for pid, name, count in kept:
        if pid in pinned:
            gx, gy = pinned[pid]
        else:
            gx, gy = free_slots[free_idx]
            free_idx += 1
        blocks.append(IsoBlock(pid, name, count, gx, gy, pid in {729103, 729104, 729109, 729110}))
    # Painter's algorithm sort: back-to-front by (gx + gy)
    blocks.sort(key=lambda b: (b.gx + b.gy, b.gx))
    return blocks


def _prism_svg(blk: IsoBlock) -> str:
    """Render one 3-face isometric prism whose height encodes real thread count."""
    cx, cy = _iso(blk.gx, blk.gy, 0.0)
    h = 12.0 + min(blk.threads, 22) * 2.1
    dx = _HALF_W * _COS30
    dy = _HALF_W * _SIN30
    top = (
        f"{cx:.1f},{cy - h - dy:.1f} {cx + dx:.1f},{cy - h:.1f} "
        f"{cx:.1f},{cy - h + dy:.1f} {cx - dx:.1f},{cy - h:.1f}"
    )
    left = (
        f"{cx - dx:.1f},{cy - h:.1f} {cx:.1f},{cy - h + dy:.1f} "
        f"{cx:.1f},{cy + dy:.1f} {cx - dx:.1f},{cy:.1f}"
    )
    right = (
        f"{cx + dx:.1f},{cy - h:.1f} {cx:.1f},{cy - h + dy:.1f} "
        f"{cx:.1f},{cy + dy:.1f} {cx + dx:.1f},{cy:.1f}"
    )
    cls = "iso-blk iso-hung" if blk.hung else "iso-blk"
    label = f"{blk.name}" if blk.pid != _IPC_PEER2_PID else "deadlock_demo #2"
    show_lbl = blk.threads >= _MIN_LABEL_THREADS or blk.pid in {
        16387,
        57351,
        270353,
        729103,
        729104,
        868371,
        884763,
    }
    lbl_svg = (
        f'<text class="iso-lbl" x="{cx:.1f}" y="{cy - h - dy - 6:.1f}" '
        f'text-anchor="middle">{escape(label)}</text>'
        if show_lbl
        else ""
    )
    return (
        f'<g class="{cls}" data-pid="{blk.pid}">'
        f"<title>{escape(blk.name)} (PID {blk.pid}, {blk.threads} threads)</title>"
        f'<polygon class="iso-l" points="{left}"/>'
        f'<polygon class="iso-r" points="{right}"/>'
        f'<polygon class="iso-t" points="{top}"/>'
        f"{lbl_svg}</g>"
    )


def _edge_path(a: IsoBlock, b: IsoBlock, lift: float = 22.0) -> str:
    """Build a quadratic curve connecting the top centers of two isometric blocks."""
    ha = 12.0 + min(a.threads, 22) * 2.1
    hb = 12.0 + min(b.threads, 22) * 2.1
    x1, y1 = _iso(a.gx, a.gy, ha)
    x2, y2 = _iso(b.gx, b.gy, hb)
    mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0 - lift
    return f"M {x1:.1f} {y1:.1f} Q {mx:.1f} {my:.1f} {x2:.1f} {y2:.1f}"


def build_isometric_hero_html() -> str:
    """Generate the inline SVG + minimal vanilla JS for the animated isometric hero."""
    blocks = load_real_blocks()
    by_pid = {b.pid: b for b in blocks}

    # Isometric ground plane grid
    grid_lines: list[str] = []
    for i in range(7):
        x1, y1 = _iso(i - 0.5, -0.5)
        x2, y2 = _iso(i - 0.5, 3.5)
        grid_lines.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>')
    for j in range(5):
        x1, y1 = _iso(-0.5, j - 0.5)
        x2, y2 = _iso(5.5, j - 0.5)
        grid_lines.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>')

    # Real waits ONLY from samples/incident_bugs/pidin_1.txt
    e_ksh = _edge_path(by_pid[57351], by_pid[49157], 18.0)
    e_ssh = _edge_path(by_pid[868371], by_pid[163853], 24.0)
    e_pid = _edge_path(by_pid[884763], by_pid[1], 24.0)
    e_ipc1 = _edge_path(by_pid[729103], by_pid[729104], 26.0)
    e_ipc2 = _edge_path(by_pid[729104], by_pid[729103], -14.0)

    mx_b = by_pid[729109]
    mx_x, mx_y = _iso(mx_b.gx, mx_b.gy, 12.0 + mx_b.threads * 2.1)
    e_mut = (
        f"M {mx_x - 16:.1f} {mx_y - 4:.1f} "
        f"C {mx_x - 42:.1f} {mx_y - 38:.1f}, {mx_x + 42:.1f} {mx_y - 38:.1f}, "
        f"{mx_x + 16:.1f} {mx_y - 4:.1f}"
    )
    ipc_x, ipc_y = _iso(3.5, 1.0, 44.0)

    prisms = "".join(_prism_svg(b) for b in blocks)
    return (
        '<div class="iso-stage" aria-label="Animated isometric map of 24 real QNX 8.0 processes">'
        '<div class="iso-bar">'
        '<span class="iso-bar-meta">samples/incident_bugs/pidin_1.txt &middot; '
        "24 real processes</span>"
        '<div class="iso-bar-right">'
        '<span id="iso-gate" class="hw-gate iso-gate-hidden">Release gate: Blocked</span>'
        '<button id="iso-replay" class="hw-btn iso-replay-btn" type="button">'
        'Replay<span class="iso-replay-ext"> (10 s)</span></button>'
        "</div></div>"
        '<svg id="iso-svg" viewBox="150 40 740 350" width="100%" style="max-height:330px;'
        'display:block" role="img" '
        'aria-label="Isometric view of 24 real QNX 8.0 processes and wait edges">'
        f'<g class="iso-grid">{"".join(grid_lines)}</g>'
        f"{prisms}"
        '<g class="iso-edges">'
        f'<path id="e-ksh" class="iso-e-nom" d="{e_ksh}"/>'
        f'<path id="e-ssh" class="iso-e-nom" d="{e_ssh}"/>'
        f'<path id="e-pid" class="iso-e-nom" d="{e_pid}"/>'
        f'<path id="e-ipc1" class="iso-e-hang" d="{e_ipc1}"/>'
        f'<path id="e-ipc2" class="iso-e-hang" d="{e_ipc2}"/>'
        f'<path id="e-mut" class="iso-e-hang" d="{e_mut}"/>'
        "</g>"
        '<g id="iso-dots">'
        '<circle class="iso-dot" data-path="e-ksh" data-phase="0.1" r="3.2"/>'
        '<circle class="iso-dot" data-path="e-ssh" data-phase="0.4" r="3.2"/>'
        '<circle class="iso-dot" data-path="e-pid" data-phase="0.7" r="3.2"/>'
        '<circle class="iso-dot iso-dot-hang" data-path="e-ipc1" data-phase="0.2" r="3.6"/>'
        '<circle class="iso-dot iso-dot-hang" data-path="e-ipc2" data-phase="0.6" r="3.6"/>'
        '<circle class="iso-dot iso-dot-hang" data-path="e-mut" data-phase="0.3" r="3.6"/>'
        "</g>"
        '<g id="iso-callouts" class="iso-callouts">'
        f'<line class="iso-co-line" x1="{ipc_x:.1f}" y1="{ipc_y - 12:.1f}" '
        f'x2="{ipc_x + 56:.1f}" y2="{ipc_y - 42:.1f}"/>'
        f'<g transform="translate({ipc_x + 92:.1f},{ipc_y - 48:.1f})">'
        '<rect x="-66" y="-13" width="132" height="23" rx="6" class="iso-co-box"/>'
        '<text y="2" text-anchor="middle" class="iso-co-t">MsgSend cycle</text></g>'
        f'<line class="iso-co-line" x1="{mx_x - 14:.1f}" y1="{mx_y - 18:.1f}" '
        f'x2="{mx_x - 62:.1f}" y2="{mx_y - 46:.1f}"/>'
        f'<g transform="translate({mx_x - 124:.1f},{mx_y - 52:.1f})">'
        '<rect x="-88" y="-13" width="176" height="23" rx="6" class="iso-co-box"/>'
        '<text y="2" text-anchor="middle" class="iso-co-t">stats_lock (owner tid 3)</text></g>'
        f'<line class="iso-co-line" x1="{mx_x - 8:.1f}" y1="{mx_y + 12:.1f}" '
        f'x2="{mx_x - 56:.1f}" y2="{mx_y + 34:.1f}"/>'
        f'<g transform="translate({mx_x - 118:.1f},{mx_y + 42:.1f})">'
        '<rect x="-84" y="-13" width="168" height="23" rx="6" class="iso-co-box"/>'
        '<text y="2" text-anchor="middle" class="iso-co-t">cfg_lock (owner tid 2)</text></g>'
        "</g></svg>"
        '<p class="iso-cap">Every block is a real process and every moving dot a real wait '
        "in one QNX 8.0 capture (<code>samples/incident_bugs</code>).</p></div>"
    )
