"""Tests for T8: kernel trace path parsing, report header, and SFTP bundle fetch."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rich.console import Console

from hangwatch.collect import SshTarget, load_snapshot
from hangwatch.model import ReportOptions
from hangwatch.report.html import render_html_report
from hangwatch.report.text import render_text_report
from hangwatch.rules import run_all
from hangwatch.watch import WatchConfig, _freeze_bundle, _PollFrame

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def test_real_incident_bugs_parses_trace_path_and_renders_header() -> None:
    """Real incident_bugs capture exposes trace_path in both HTML and terminal reports."""
    snap = load_snapshot(SAMPLES / "incident_bugs")
    assert snap.trace_path == "/tmp/hangwatch-mutex-11846.kev"
    findings = run_all(snap)

    html = render_html_report(snap, findings)
    assert "Kernel trace captured on target:" in html
    assert "/tmp/hangwatch-mutex-11846.kev" in html
    assert "Momentics System Profiler" in html

    buf = io.StringIO()
    console = Console(file=buf, width=140, force_terminal=False)
    render_text_report(snap, findings, ReportOptions(mode="offline"), console=console)
    text = buf.getvalue()
    assert "Kernel trace captured on target: /tmp/hangwatch-mutex-11846.kev" in text
    assert "Momentics System Profiler" in text


@dataclass
class _FakeStat:
    st_size: int


class _FakeSftp:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.closed = False

    def stat(self, _path: str) -> _FakeStat:
        return _FakeStat(st_size=len(self._payload))

    def get(self, _remote: str, local: str) -> None:
        Path(local).write_bytes(self._payload)

    def close(self) -> None:
        self.closed = True


class _FakeSshWithSftp:
    def __init__(self, payload: bytes) -> None:
        self._sftp = _FakeSftp(payload)

    def set_missing_host_key_policy(self, _policy: Any) -> None:
        return None

    def connect(self, _hostname: str, **_kwargs: Any) -> None:
        return None

    def exec_command(self, _command: str) -> tuple[Any, Any, Any]:
        return (io.BytesIO(b""), io.BytesIO(b""), io.BytesIO(b""))

    def open_sftp(self) -> _FakeSftp:
        return self._sftp

    def close(self) -> None:
        return None


def test_watch_freeze_bundle_fetches_kernel_trace_via_sftp_and_hashes_it(tmp_path: Path) -> None:
    """``_freeze_bundle`` downloads trace_path into ``kernel.kev`` and adds it to MANIFEST."""
    pidin_text = (SAMPLES / "incident_bugs" / "pidin_3.txt").read_text(encoding="utf-8")
    daemon_json = (SAMPLES / "incident_bugs" / "hangwatch_3.json").read_text(encoding="utf-8")
    ssh = _FakeSshWithSftp(b"FAKE-KEV-TRACE-BYTES")
    cfg = WatchConfig(target=SshTarget(host="192.168.122.50"), out_dir=tmp_path, interval=1.0)
    frames = [_PollFrame(pidin_text=pidin_text, daemon_json=daemon_json)]

    bundle = _freeze_bundle(ssh, cfg, frames, "mutex_deadlock")
    kev = bundle / "kernel.kev"
    assert kev.read_bytes() == b"FAKE-KEV-TRACE-BYTES"
    manifest = (bundle / "MANIFEST.sha256").read_text(encoding="utf-8")
    assert "  kernel.kev" in manifest
