"""Render clean 1200 px dark-on-light diagrams and cropped report graph for the QNX codelab."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "docs" / "codelab" / "img"
_SANS = 'font-family="Segoe UI,system-ui,sans-serif"'
_MONO = 'font-family="Consolas,monospace"'

IPC_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="420" viewBox="0 0 1200 420">'
    "<defs>"
    '<marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="8" markerHeight="8" orient="auto">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="#cf222e"/></marker></defs>'
    '<rect width="1200" height="420" fill="#ffffff"/>'
    f'<text x="600" y="42" text-anchor="middle" {_SANS} font-size="24" font-weight="700" '
    'fill="#1f2328">Message-Passing Deadlock (IPC Cycle)</text>'
    f'<text x="600" y="68" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "Both processes call MsgSend() before MsgReceive() - circular SEND wait</text>"
    '<rect x="110" y="135" width="320" height="150" rx="14" fill="#fff5f5" '
    'stroke="#cf222e" stroke-width="3"/>'
    f'<text x="270" y="185" text-anchor="middle" {_MONO} font-size="22" font-weight="700" '
    'fill="#1f2328">ipc_cycle a</text>'
    f'<text x="270" y="218" text-anchor="middle" {_SANS} font-size="16" fill="#57606a">'
    "PID 1888277 · tid 1</text>"
    '<rect x="195" y="236" width="150" height="30" rx="15" fill="#cf222e"/>'
    f'<text x="270" y="256" text-anchor="middle" {_SANS} font-size="14" font-weight="700" '
    'fill="#ffffff">STATE: SEND</text>'
    '<rect x="770" y="135" width="320" height="150" rx="14" fill="#fff5f5" '
    'stroke="#cf222e" stroke-width="3"/>'
    f'<text x="930" y="185" text-anchor="middle" {_MONO} font-size="22" font-weight="700" '
    'fill="#1f2328">ipc_cycle b</text>'
    f'<text x="930" y="218" text-anchor="middle" {_SANS} font-size="16" fill="#57606a">'
    "PID 1888278 · tid 1</text>"
    '<rect x="855" y="236" width="150" height="30" rx="15" fill="#cf222e"/>'
    f'<text x="930" y="256" text-anchor="middle" {_SANS} font-size="14" font-weight="700" '
    'fill="#ffffff">STATE: SEND</text>'
    '<path d="M 435 178 Q 600 118 762 178" fill="none" stroke="#cf222e" '
    'stroke-width="3.5" marker-end="url(#arr)"/>'
    '<rect x="495" y="122" width="210" height="30" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>'
    f'<text x="600" y="142" text-anchor="middle" {_MONO} font-size="14" font-weight="600" '
    'fill="#cf222e">MsgSend() -> blocked on b</text>'
    '<path d="M 765 242 Q 600 302 438 242" fill="none" stroke="#cf222e" '
    'stroke-width="3.5" marker-end="url(#arr)"/>'
    '<rect x="495" y="268" width="210" height="30" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>'
    f'<text x="600" y="288" text-anchor="middle" {_MONO} font-size="14" font-weight="600" '
    'fill="#cf222e">MsgSend() -> blocked on a</text>'
    f'<text x="600" y="375" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "Fix: serve each channel from a dedicated MsgReceive() thread before MsgSend()</text>"
    "</svg>"
)

ABBA_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="460" viewBox="0 0 1200 460">'
    "<defs>"
    '<marker id="arr-red" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="8" markerHeight="8" orient="auto">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="#cf222e"/></marker>'
    '<marker id="arr-grn" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="8" markerHeight="8" orient="auto">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="#1a7f37"/></marker></defs>'
    '<rect width="1200" height="460" fill="#ffffff"/>'
    f'<text x="600" y="42" text-anchor="middle" {_SANS} font-size="24" font-weight="700" '
    'fill="#1f2328">ABBA Mutex Deadlock (Lock-Order Inversion)</text>'
    f'<text x="600" y="68" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "Each thread owns one mutex and blocks forever waiting for the other</text>"
    '<rect x="100" y="135" width="280" height="110" rx="12" fill="#ddf4ff" '
    'stroke="#0969da" stroke-width="2.8"/>'
    f'<text x="240" y="178" text-anchor="middle" {_MONO} font-size="20" font-weight="700" '
    'fill="#1f2328">takes_A_then_B</text>'
    f'<text x="240" y="210" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "tid 2 · STATE: MUTEX</text>"
    '<rect x="820" y="135" width="280" height="110" rx="12" fill="#ddf4ff" '
    'stroke="#0969da" stroke-width="2.8"/>'
    f'<text x="960" y="178" text-anchor="middle" {_MONO} font-size="20" font-weight="700" '
    'fill="#1f2328">takes_B_then_A</text>'
    f'<text x="960" y="210" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "tid 3 · STATE: MUTEX</text>"
    '<rect x="505" y="105" width="190" height="72" rx="10" fill="#fff8c5" '
    'stroke="#9a6700" stroke-width="2.5"/>'
    f'<text x="600" y="136" text-anchor="middle" {_MONO} font-size="20" font-weight="700" '
    'fill="#1f2328">mutex A</text>'
    f'<text x="600" y="160" text-anchor="middle" {_MONO} font-size="13" fill="#57606a">'
    "abba+0x2008</text>"
    '<rect x="505" y="255" width="190" height="72" rx="10" fill="#fff8c5" '
    'stroke="#9a6700" stroke-width="2.5"/>'
    f'<text x="600" y="286" text-anchor="middle" {_MONO} font-size="20" font-weight="700" '
    'fill="#1f2328">mutex B</text>'
    f'<text x="600" y="310" text-anchor="middle" {_MONO} font-size="13" fill="#57606a">'
    "abba+0x2010</text>"
    '<line x1="382" y1="168" x2="500" y2="145" stroke="#1a7f37" stroke-width="3" '
    'marker-end="url(#arr-grn)"/>'
    f'<text x="438" y="142" text-anchor="middle" {_SANS} font-size="14" font-weight="700" '
    'fill="#1a7f37">owns</text>'
    '<line x1="382" y1="215" x2="500" y2="282" stroke="#cf222e" stroke-width="3" '
    'stroke-dasharray="8 5" marker-end="url(#arr-red)"/>'
    f'<text x="424" y="274" text-anchor="middle" {_SANS} font-size="14" font-weight="700" '
    'fill="#cf222e">waits for</text>'
    '<line x1="818" y1="215" x2="700" y2="282" stroke="#1a7f37" stroke-width="3" '
    'marker-end="url(#arr-grn)"/>'
    f'<text x="772" y="274" text-anchor="middle" {_SANS} font-size="14" font-weight="700" '
    'fill="#1a7f37">owns</text>'
    '<line x1="818" y1="168" x2="700" y2="145" stroke="#cf222e" stroke-width="3" '
    'stroke-dasharray="8 5" marker-end="url(#arr-red)"/>'
    f'<text x="762" y="142" text-anchor="middle" {_SANS} font-size="14" font-weight="700" '
    'fill="#cf222e">waits for</text>'
    f'<text x="600" y="408" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "Fix: enforce one global lock order - take A before B in both threads</text>"
    "</svg>"
)

ORPHAN_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="400" viewBox="0 0 1200 400">'
    "<defs>"
    '<marker id="arr-red" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="8" markerHeight="8" orient="auto">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="#cf222e"/></marker></defs>'
    '<rect width="1200" height="400" fill="#ffffff"/>'
    f'<text x="600" y="42" text-anchor="middle" {_SANS} font-size="24" font-weight="700" '
    'fill="#1f2328">Orphaned Mutex (Hang With No Cycle)</text>'
    f'<text x="600" y="68" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "Owner thread returned on an error path without unlocking - no cycle exists</text>"
    '<rect x="110" y="135" width="320" height="140" rx="14" fill="#ddf4ff" '
    'stroke="#0969da" stroke-width="3"/>'
    f'<text x="270" y="185" text-anchor="middle" {_MONO} font-size="21" font-weight="700" '
    'fill="#1f2328">control_loop</text>'
    f'<text x="270" y="216" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "tid 2 · STATE: MUTEX</text>"
    f'<text x="270" y="244" text-anchor="middle" {_SANS} font-size="14" font-weight="600" '
    'fill="#cf222e">Blocked forever</text>'
    '<rect x="770" y="135" width="320" height="140" rx="14" fill="#f6f8fa" '
    'stroke="#8c959f" stroke-width="3" stroke-dasharray="10 6"/>'
    f'<text x="930" y="185" text-anchor="middle" {_MONO} font-size="21" font-weight="700" '
    'fill="#57606a">tid 3 (exited)</text>'
    f'<text x="930" y="216" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "calib_loader returned holding lock</text>"
    '<rect x="850" y="232" width="160" height="28" rx="14" fill="#6e7781"/>'
    f'<text x="930" y="251" text-anchor="middle" {_SANS} font-size="13" font-weight="700" '
    'fill="#ffffff">NO LONGER ALIVE</text>'
    '<line x1="435" y1="205" x2="762" y2="205" stroke="#cf222e" stroke-width="3.5" '
    'marker-end="url(#arr-red)"/>'
    '<rect x="492" y="164" width="216" height="32" rx="6" fill="#fff8c5" '
    'stroke="#9a6700" stroke-width="1.8"/>'
    f'<text x="600" y="185" text-anchor="middle" {_MONO} font-size="14" font-weight="700" '
    'fill="#1f2328">waits for calib_lock</text>'
    f'<text x="600" y="348" text-anchor="middle" {_SANS} font-size="15" fill="#57606a">'
    "Fix: unlock on every error path or use pthread_mutexattr_setrobust()</text>"
    "</svg>"
)


def _launch_browser(pw: Any) -> Any:
    """Launch Playwright Chromium, falling back to system Edge/Chrome channels."""
    for channel in (None, "msedge", "chrome"):
        try:
            return pw.chromium.launch() if channel is None else pw.chromium.launch(channel=channel)
        except Exception:
            continue
    msg = "No Chromium, Edge, or Chrome binary available for Playwright"
    raise RuntimeError(msg)


def main() -> int:
    """Render all 4 codelab PNG images into ``docs/codelab/img/``."""
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    sync_api: Any = importlib.import_module("playwright.sync_api")
    diagrams = [
        ("ipc-cycle.png", IPC_SVG, 420),
        ("abba-mutex.png", ABBA_SVG, 460),
        ("orphan-mutex.png", ORPHAN_SVG, 400),
    ]
    with sync_api.sync_playwright() as pw:
        browser = _launch_browser(pw)
        for filename, svg, height in diagrams:
            page = browser.new_page(viewport={"width": 1200, "height": height})
            page.set_content(f"<html><body style='margin:0'>{svg}</body></html>")
            out = IMG_DIR / filename
            page.screenshot(path=str(out))
            print(f"Wrote {out.relative_to(ROOT).as_posix()}")
            page.close()

        page = browser.new_page(viewport={"width": 1200, "height": 800}, color_scheme="dark")
        page.goto((ROOT / "docs" / "index.html").resolve().as_uri(), wait_until="load")
        page.locator("#svg-wrap").screenshot(path=str(IMG_DIR / "report-graph.png"))
        print("Wrote docs/codelab/img/report-graph.png")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
