"""Tests for T2: live SSE dashboard, session recorder, replay loader, and static frames."""

from __future__ import annotations

import io
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

from hangwatch.collect import REMOTE_COMMANDS, SshTarget, load_snapshot
from hangwatch.dashboard import (
    DashboardConfig,
    RecordConfig,
    build_frame,
    format_sse_event,
    frames_from_capture,
    iter_live_frames,
    iter_replay_frames,
    load_replay_session,
    make_handler,
    record_session,
)

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
_THREE_FRAMES = 3
_TWO_FRAMES = 2


class _FakeSsh:
    """Minimal SshClientProtocol fake returning real incident_bugs text outputs."""

    def __init__(self, pidin: str, daemon: str, hogs: str) -> None:
        self._outputs = {
            REMOTE_COMMANDS["pidin.txt"]: pidin,
            "cat /dev/hangwatch 2>/dev/null || true": daemon,
            "hogs -i 1 -s 1": hogs,
        }
        self.closed = False

    def set_missing_host_key_policy(self, _policy: Any) -> None:
        return None

    def connect(self, hostname: str, **_kwargs: Any) -> None:
        _ = hostname

    def exec_command(self, command: str) -> tuple[Any, Any, Any]:
        payload = self._outputs.get(command, "").encode("utf-8")
        return (io.BytesIO(b""), io.BytesIO(payload), io.BytesIO(b""))

    def close(self) -> None:
        self.closed = True


def _make_fake_ssh() -> _FakeSsh:
    bugs = SAMPLES / "incident_bugs"
    return _FakeSsh(
        pidin=(bugs / "pidin_3.txt").read_text(encoding="utf-8"),
        daemon=(bugs / "hangwatch_3.json").read_text(encoding="utf-8"),
        hogs=(bugs / "hogs.txt").read_text(encoding="utf-8"),
    )


def test_build_frame_and_replay_from_real_samples() -> None:
    """Frame builder produces valid schema with resolved mutex names and BLOCKED/PASS gate."""
    snap = load_snapshot(SAMPLES / "incident_bugs")
    frame = build_frame(snap, scan=3, t=4.0)
    assert frame["gate"]["status"] == "BLOCKED"
    assert frame["gate"]["critical"] >= _TWO_FRAMES
    assert any(t["mutex_name"] == "stats_lock" for t in frame["threads"])
    assert len(frame["cpu"]) > 0

    frames = frames_from_capture(SAMPLES / "incident_bugs")
    assert len(frames) == _THREE_FRAMES

    meta, replay_frames = load_replay_session(SAMPLES / "incident_fixed")
    assert meta["frame_count"] == _THREE_FRAMES
    assert replay_frames[-1]["gate"]["status"] == "PASS"


def test_record_session_and_load_recorded_replay(tmp_path: Path) -> None:
    """``record_session`` writes session.json + frames/NNNN.json readable by replay loader."""
    fake = _make_fake_ssh()
    cfg = RecordConfig(target=SshTarget(host="192.168.122.50"), seconds=2, out_dir=tmp_path)
    record_session(cfg, client=fake)
    assert fake.closed
    assert (tmp_path / "session.json").is_file()
    assert (tmp_path / "frames" / "0001.json").is_file()
    assert (tmp_path / "frames" / "0002.json").is_file()

    meta, loaded = load_replay_session(tmp_path)
    assert meta["frame_count"] == _TWO_FRAMES
    assert len(loaded) == _TWO_FRAMES
    assert loaded[0]["gate"]["status"] == "BLOCKED"


def test_live_sse_server_with_fake_ssh() -> None:
    """HTTP server serves ``/`` HTML and ``/events`` SSE stream from a fake SSH client."""
    cfg = DashboardConfig(host="192.168.122.50", port=0)
    live = list(iter_live_frames(cfg, client=_make_fake_ssh(), max_frames=2))
    assert len(live) == _TWO_FRAMES
    assert format_sse_event(live[0]).startswith(b"data: ")
    assert len(list(iter_replay_frames(SAMPLES / "incident_bugs"))) == _THREE_FRAMES

    handler = make_handler(cfg, client=_make_fake_ssh(), max_frames=1)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            assert "Hangwatch Live" in html
            assert "Fig. 2" in html
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/static/theme.css", timeout=5) as resp:
            css = resp.read().decode("utf-8")
            assert "--accent" in css
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/static/app.js", timeout=5) as resp:
            js = resp.read().decode("utf-8")
            assert "HWGraph" in js
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/events", timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            assert raw.startswith("data: ")
            event = json.loads(raw.split("data: ", 1)[1].strip())
            assert event["scan"] == 1
            assert event["gate"]["status"] == "BLOCKED"
    finally:
        server.shutdown()
        server.server_close()
