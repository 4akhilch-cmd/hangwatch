"""Capture README screenshots of docs HTML reports and the Pyodide browser app."""

from __future__ import annotations

import functools
import http.server
import importlib
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
VIEWPORT = {"width": 1280, "height": 800}


def _launch_browser(pw: Any) -> Any:
    """Launch Playwright Chromium, falling back to system Edge/Chrome channels."""
    for channel in (None, "msedge", "chrome"):
        try:
            return pw.chromium.launch() if channel is None else pw.chromium.launch(channel=channel)
        except Exception:
            continue
    msg = "No Chromium, Edge, or Chrome binary available for Playwright"
    raise RuntimeError(msg)


def _start_docs_server() -> tuple[http.server.ThreadingHTTPServer, int]:
    """Serve ``docs/`` on an ephemeral localhost port for Pyodide fetch requests."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "docs"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, int(server.server_address[1])


def capture_screenshots() -> list[Path]:
    """Render offline HTML reports and the live Pyodide app in headless Chromium."""
    sync_api: Any = importlib.import_module("playwright.sync_api")
    out_dir = ROOT / "docs" / "img"
    out_dir.mkdir(parents=True, exist_ok=True)
    targets = [
        (ROOT / "docs" / "index.html", out_dir / "report.png"),
        (ROOT / "docs" / "verify.html", out_dir / "verify.png"),
        (ROOT / "docs" / "orphan.html", out_dir / "orphan.png"),
    ]
    written: list[Path] = []
    server, port = _start_docs_server()
    try:
        with sync_api.sync_playwright() as pw:
            browser = _launch_browser(pw)
            page = browser.new_page(viewport=VIEWPORT, color_scheme="dark")
            for html_path, png_path in targets:
                page.goto(html_path.resolve().as_uri(), wait_until="load")
                page.screenshot(path=str(png_path), full_page=False)
                written.append(png_path)
                print(f"Wrote {png_path.relative_to(ROOT).as_posix()}")

            page.goto(f"http://127.0.0.1:{port}/app.html", wait_until="domcontentloaded")
            page.wait_for_function(
                "() => { const f = document.getElementById('report-frame');"
                " return f && f.srcdoc && f.srcdoc.includes('2 deadlocks'); }",
                timeout=45000,
            )
            page.wait_for_timeout(500)
            app_png = out_dir / "app.png"
            page.screenshot(path=str(app_png), full_page=False)
            written.append(app_png)
            print(f"Wrote {app_png.relative_to(ROOT).as_posix()}")

            page.set_viewport_size({"width": 1280, "height": 720})
            page.goto(f"http://127.0.0.1:{port}/live.html", wait_until="domcontentloaded")
            page.wait_for_selector(".swim-row", timeout=15000)
            page.wait_for_timeout(400)
            dash_png = out_dir / "dashboard.png"
            page.screenshot(path=str(dash_png), full_page=False)
            written.append(dash_png)
            print(f"Wrote {dash_png.relative_to(ROOT).as_posix()}")
            browser.close()
    finally:
        server.shutdown()
    return written


def main() -> int:
    """Entry point for capturing README report and browser app screenshots."""
    capture_screenshots()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
