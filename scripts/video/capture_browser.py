"""Capture real 1080p browser footage from local docs/ and GitHub using Playwright."""

from __future__ import annotations

import functools
import http.server
import socketserver
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from common import DOCS_DIR, HEIGHT, WIDTH, NormalizeOptions, normalize_segment
from playwright.sync_api import Browser, Page, Playwright, sync_playwright


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        _ = (format, args)


class _LocalDocsServer:
    def __init__(self, root: Path) -> None:
        self._root = root
        self._httpd: socketserver.TCPServer | None = None
        self._thread: threading.Thread | None = None
        self.base_url = ""

    def __enter__(self) -> _LocalDocsServer:
        handler = functools.partial(_QuietHandler, directory=str(self._root))
        socketserver.TCPServer.allow_reuse_address = True
        self._httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        port = self._httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()


@dataclass
class BrowserSegmentSpec:
    key: str
    url: str
    duration_s: float
    prepare: Callable[[Page], None] | None = None
    wait_until: str = "networkidle"


def _hide_github_chrome(page: Page) -> None:
    """Remove GitHub header, footer, octocat logos, and non-essential popups."""
    page.evaluate(
        """() => {
            for (const sel of [
                'header', '.AppHeader', '.Header', '.Header-old', '.js-header-wrapper',
                'footer', '.footer', '.flash-banner', '[data-testid="cookie-banner"]',
                '.js-notice', '.SignupPrompt', 'svg.octicon-mark-github',
                '[aria-label="Homepage"]'
            ]) {
                document.querySelectorAll(sel).forEach(el => { el.style.display = 'none'; });
            }
        }"""
    )


def _prepare_hero(page: Page) -> None:
    page.wait_for_selector("#iso-svg", timeout=15000)
    page.evaluate("document.fonts && document.fonts.ready")
    page.evaluate("window.scrollTo(0, 0)")
    replay = page.locator("#iso-replay")
    if replay.count() > 0:
        replay.click()


def _prepare_live_present(page: Page) -> None:
    page.wait_for_selector("#fig1-graph svg", timeout=15000)
    page.evaluate("document.fonts && document.fonts.ready")
    page.evaluate("window.scrollTo(0, 0)")
    # Permanently hide the page's own bottom caption bar so app.js cannot re-show it
    page.add_style_tag(content="#present-caption { display: none !important; }")


def _prepare_system_hostage(page: Page) -> None:
    page.evaluate("document.fonts && document.fonts.ready")
    page.evaluate(
        """() => {
            const nodes = [...document.querySelectorAll('h1,h2,h3,section,article,div,tr')];
            const target = nodes.find(el =>
                el.textContent && el.textContent.includes('devc-ser8250') &&
                el.textContent.includes('Hostage client') &&
                el.getBoundingClientRect().height < 600
            ) || nodes.find(el => el.textContent && el.textContent.includes('devc-ser8250'));
            if (target) {
                const y = target.getBoundingClientRect().top + window.scrollY - 64;
                window.scrollTo({ top: Math.max(0, y), behavior: 'instant' });
            }
        }"""
    )


def _prepare_matrix_github(page: Page) -> None:
    _hide_github_chrome(page)
    page.evaluate(
        """() => {
            const tbl = document.querySelector('article table') || document.querySelector('table');
            if (tbl) {
                const y = tbl.getBoundingClientRect().top + window.scrollY - 120;
                window.scrollTo({ top: Math.max(0, y), behavior: 'instant' });
            }
        }"""
    )


def _prepare_codelab_pr(page: Page) -> None:
    _hide_github_chrome(page)
    page.wait_for_timeout(1500)
    # Click a visible diagram in the PR Files tree so GitHub loads and displays it
    for fname in ("report-graph.png", "abba-mutex.png", "ipc-cycle.png"):
        loc = page.locator(f"a:has-text('{fname}'):visible, span:has-text('{fname}'):visible")
        if loc.count() > 0:
            loc.first.click(timeout=5000)
            page.wait_for_timeout(2500)
            break
    _hide_github_chrome(page)
    page.evaluate(
        """() => {
            const imgs = [...document.querySelectorAll('img')].filter(img => {
                const r = img.getBoundingClientRect();
                const src = img.src || '';
                const notAvatar = !src.includes('avatars.githubusercontent.com');
                return r.width >= 200 && r.height >= 120 && notAvatar;
            });
            if (imgs.length > 0) {
                const y = imgs[0].getBoundingClientRect().top + window.scrollY - 120;
                window.scrollTo({ top: Math.max(0, y), behavior: 'instant' });
            }
        }"""
    )


def _prepare_endcard(page: Page) -> None:
    page.wait_for_selector("#iso-svg", timeout=15000)
    page.evaluate("document.fonts && document.fonts.ready")
    page.evaluate("window.scrollTo(0, 0)")
    page.evaluate(
        """() => {
            const bar = document.createElement('div');
            bar.id = 'video-url-strip';
            bar.style.cssText = [
                'position: sticky', 'top: 0', 'z-index: 9999',
                'display: flex', 'align-items: center', 'justify-content: center',
                'padding: 10px 24px', 'background: #0B0D12', 'color: #E6E9EF',
                'border-bottom: 1px solid #232834',
                'font-family: ui-monospace, Consolas, monospace', 'font-size: 20px',
                'font-weight: 600', 'letter-spacing: 0.01em'
            ].join(';');
            bar.textContent = 'https://4akhilch-cmd.github.io/hangwatch';
            document.body.prepend(bar);
        }"""
    )


def _launch_chromium(p: Playwright) -> Browser:
    """Launch Playwright Chromium, falling back to any installed ms-playwright revision."""
    try:
        return p.chromium.launch(headless=True)
    except Exception:
        ms_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
        patterns = (
            "chromium-*/chrome-win*/chrome.exe",
            "chromium_headless_shell-*/chrome-headless-shell-win*/chrome-headless-shell.exe",
        )
        if ms_pw.exists():
            for pattern in patterns:
                matches = sorted(ms_pw.glob(pattern), reverse=True)
                if matches:
                    return p.chromium.launch(headless=True, executable_path=str(matches[0]))
        raise


def _build_specs(base: str, durations: dict[str, float]) -> list[BrowserSegmentSpec]:
    return [
        BrowserSegmentSpec("hero", f"{base}/index.html", durations["hero"], _prepare_hero),
        BrowserSegmentSpec(
            "live_present",
            f"{base}/live.html?present=1&speed=2&t=8",
            durations["live_present"],
            _prepare_live_present,
        ),
        BrowserSegmentSpec(
            "system_hostage",
            f"{base}/system_hostage.html",
            durations["system_hostage"],
            _prepare_system_hostage,
        ),
        BrowserSegmentSpec(
            "matrix",
            "https://github.com/4akhilch-cmd/hangwatch/blob/main/docs/evidence/MATRIX.md",
            durations["matrix"],
            _prepare_matrix_github,
            wait_until="domcontentloaded",
        ),
        BrowserSegmentSpec(
            "codelab",
            "https://github.com/qnx/codelabs/pull/163/files",
            durations["codelab"],
            _prepare_codelab_pr,
            wait_until="domcontentloaded",
        ),
        BrowserSegmentSpec(
            "endcard",
            f"{base}/index.html?hero_t=9.2",
            durations["endcard"],
            _prepare_endcard,
        ),
    ]


def _record_one_spec(
    browser: Browser,
    spec: BrowserSegmentSpec,
    raw_dir: Path,
    work_dir: Path,
    ffmpeg: str,
) -> Path:
    seg_raw_dir = raw_dir / spec.key
    seg_raw_dir.mkdir(parents=True, exist_ok=True)
    for old in seg_raw_dir.glob("*.webm"):
        old.unlink(missing_ok=True)

    t_ctx = time.monotonic()
    context = browser.new_context(
        viewport={"width": WIDTH, "height": HEIGHT},
        device_scale_factor=1,
        record_video_dir=str(seg_raw_dir),
        record_video_size={"width": WIDTH, "height": HEIGHT},
    )
    page = context.new_page()
    page.goto(spec.url, wait_until=spec.wait_until, timeout=45000)
    if spec.wait_until == "domcontentloaded":
        page.wait_for_timeout(2000)
    if spec.prepare is not None:
        spec.prepare(page)

    trim_start = max(0.0, time.monotonic() - t_ctx + 0.15)
    page.wait_for_timeout(round((spec.duration_s + 2.5) * 1000))

    video = page.video
    context.close()
    assert video is not None
    webm_path = Path(video.path())

    mp4_path = work_dir / f"seg_{spec.key}.mp4"
    normalize_segment(
        webm_path,
        mp4_path,
        ffmpeg,
        NormalizeOptions(trim_start=trim_start, duration=spec.duration_s),
    )
    webm_path.unlink(missing_ok=True)
    print(f"  [browser] captured {spec.key} ({spec.duration_s:.1f}s) -> {mp4_path.name}")
    return mp4_path


def capture_browser_segments(
    work_dir: Path,
    ffmpeg: str,
    durations: dict[str, float],
) -> dict[str, Path]:
    """Record all browser segments via Playwright and normalize to 1080p 30fps MP4."""
    raw_dir = work_dir / "browser_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_paths: dict[str, Path] = {}

    with _LocalDocsServer(DOCS_DIR) as srv, sync_playwright() as p:
        specs = _build_specs(srv.base_url, durations)
        browser = _launch_chromium(p)
        try:
            for spec in specs:
                out_paths[spec.key] = _record_one_spec(browser, spec, raw_dir, work_dir, ffmpeg)
        finally:
            browser.close()

    return out_paths
