"""Capture README screenshots of ``docs/index.html`` and ``docs/verify.html`` via Playwright."""

from __future__ import annotations

import importlib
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


def capture_screenshots() -> list[Path]:
    """Render offline HTML reports in headless Chromium and save 1280x800 PNGs."""
    sync_api: Any = importlib.import_module("playwright.sync_api")
    out_dir = ROOT / "docs" / "img"
    out_dir.mkdir(parents=True, exist_ok=True)
    targets = [
        (ROOT / "docs" / "index.html", out_dir / "report.png"),
        (ROOT / "docs" / "verify.html", out_dir / "verify.png"),
    ]
    written: list[Path] = []
    with sync_api.sync_playwright() as pw:
        browser = _launch_browser(pw)
        page = browser.new_page(viewport=VIEWPORT)
        for html_path, png_path in targets:
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.screenshot(path=str(png_path), full_page=False)
            written.append(png_path)
            print(f"Wrote {png_path.relative_to(ROOT).as_posix()}")
        browser.close()
    return written


def main() -> int:
    """Entry point for capturing README report screenshots."""
    capture_screenshots()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
