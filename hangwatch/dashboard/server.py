"""Stdlib HTTP + Server-Sent Events (SSE) server for ``hangwatch dashboard``."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from hangwatch.collect import REMOTE_COMMANDS, SshClientProtocol, SshTarget
from hangwatch.dashboard.frames import build_frame, load_replay_session
from hangwatch.watch import (
    _DAEMON_CMD,
    _WATCH_HOGS_CMD,
    _build_poll_snapshot,
    _exec_text,
    _open_ssh,
)

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_STATIC_INDEX = _STATIC_DIR / "index.html"
_THEME_CSS = Path(__file__).resolve().parent.parent / "report" / "theme.css"
_ALLOWED_JS = {"graph.js", "timeline.js", "app.js"}


@dataclass(frozen=True)
class DashboardConfig:
    """Runtime options for ``hangwatch dashboard``."""

    host: str = ""
    port: int = 8765
    user: str = "root"
    replay_dir: Path | None = None
    binaries_dir: Path | None = None
    interval: float = 1.0


def iter_live_frames(
    cfg: DashboardConfig,
    client: SshClientProtocol | None = None,
    max_frames: int | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield live JSON dashboard frames by polling a QNX target over SSH."""
    ssh = _open_ssh(SshTarget(host=cfg.host, user=cfg.user), client=client)
    source = f"{cfg.user}@{cfg.host}"
    hogs_text = ""
    scan = 0
    try:
        while max_frames is None or scan < max_frames:
            scan += 1
            pidin_text = _exec_text(ssh, REMOTE_COMMANDS["pidin.txt"])
            daemon_json = _exec_text(ssh, _DAEMON_CMD)
            if scan == 1 or scan % 5 == 0:
                hogs_text = _exec_text(ssh, _WATCH_HOGS_CMD)
            snap = _build_poll_snapshot(source, pidin_text, daemon_json, hogs_text)
            yield build_frame(snap, scan=scan, t=(scan - 1) * cfg.interval)
            if (max_frames is None or scan < max_frames) and client is None:
                time.sleep(cfg.interval)
    finally:
        ssh.close()


def iter_replay_frames(
    replay_dir: Path, binaries_dir: Path | None = None
) -> Iterator[dict[str, Any]]:
    """Yield frames from a recorded session or capture folder."""
    _, frames = load_replay_session(replay_dir, binaries_dir=binaries_dir)
    yield from frames


def format_sse_event(frame: dict[str, Any]) -> bytes:
    """Encode a single dashboard frame as an SSE ``data:`` event."""
    return f"data: {json.dumps(frame)}\n\n".encode()


def _stream_sse(
    handler: BaseHTTPRequestHandler,
    cfg: DashboardConfig,
    client: SshClientProtocol | None,
    max_frames: int | None,
) -> None:
    """Write an SSE event stream for live or replay frames to ``handler``."""
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()
    stream = (
        iter_replay_frames(cfg.replay_dir, binaries_dir=cfg.binaries_dir)
        if cfg.replay_dir is not None
        else iter_live_frames(cfg, client=client, max_frames=max_frames)
    )
    for frame in stream:
        try:
            handler.wfile.write(format_sse_event(frame))
            handler.wfile.flush()
            if cfg.replay_dir is not None and max_frames is None:
                time.sleep(cfg.interval)
        except OSError:
            break


def make_handler(
    cfg: DashboardConfig,
    client: SshClientProtocol | None = None,
    max_frames: int | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Create a request handler class serving ``/`` and ``/events``."""

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            _ = (format, args)

        def _send_bytes(self, body: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in {"/", "/index.html"}:
                self._send_bytes(_STATIC_INDEX.read_bytes(), "text/html; charset=utf-8")
                return
            if path == "/static/theme.css":
                self._send_bytes(_THEME_CSS.read_bytes(), "text/css; charset=utf-8")
                return
            if path.startswith("/static/"):
                name = path.removeprefix("/static/")
                if name in _ALLOWED_JS:
                    self._send_bytes(
                        (_STATIC_DIR / name).read_bytes(),
                        "application/javascript; charset=utf-8",
                    )
                    return
            if path == "/events":
                _stream_sse(self, cfg, client, max_frames)
                return
            self.send_error(404)

    return _Handler


def serve_dashboard(cfg: DashboardConfig) -> None:
    """Start the blocking HTTP + SSE dashboard server."""
    handler = make_handler(cfg)
    server = ThreadingHTTPServer(("127.0.0.1", cfg.port), handler)
    mode = f"replay {cfg.replay_dir}" if cfg.replay_dir else f"live {cfg.user}@{cfg.host}"
    print(f"Hangwatch dashboard ({mode}) listening at http://127.0.0.1:{cfg.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
