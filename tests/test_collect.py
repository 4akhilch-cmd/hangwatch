"""Tests for SSH diagnostic collection and ``collect`` / ``analyze --host`` CLI flows."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import paramiko
import pytest
from typer.testing import CliRunner

from hangwatch.cli import app
from hangwatch.collect import REMOTE_COMMANDS, SshTarget, collect_ssh

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"
CRITICAL_EXIT = 2


class _FakeSSHClient:
    """Minimal mock of ``paramiko.SSHClient`` serving sample files for remote commands."""

    def __init__(self, sample_dir: Path) -> None:
        self.sample_dir = sample_dir
        self.connected_with: dict[str, Any] = {}
        self.executed: list[str] = []
        self.closed = False

    def set_missing_host_key_policy(self, policy: object) -> None:
        del policy

    def connect(self, **kwargs: Any) -> None:
        self.connected_with = kwargs

    def exec_command(self, command: str) -> tuple[BytesIO, BytesIO, BytesIO]:
        self.executed.append(command)
        for filename, expected_cmd in REMOTE_COMMANDS.items():
            if command == expected_cmd:
                data = (self.sample_dir / filename).read_bytes()
                return BytesIO(), BytesIO(data), BytesIO()
        return BytesIO(), BytesIO(b""), BytesIO()

    def close(self) -> None:
        self.closed = True


def test_collect_ssh_writes_files_and_parses_snapshot(tmp_path: Path) -> None:
    """collect_ssh executes all four QNX commands, writes files, and parses Snapshot."""
    fake_client = _FakeSSHClient(DEMO_DIR)
    target = SshTarget(host="192.168.122.50", user="root", key=Path("~/.ssh/id_ed25519"))
    out_dir = tmp_path / "live_capture"

    snapshot = collect_ssh(target, out_dir, client=fake_client)
    assert fake_client.closed
    assert fake_client.connected_with["hostname"] == "192.168.122.50"
    assert fake_client.connected_with["username"] == "root"
    assert set(fake_client.executed) == set(REMOTE_COMMANDS.values())
    for filename in REMOTE_COMMANDS:
        assert (out_dir / filename).is_file()
    assert snapshot.source == "root@192.168.122.50"
    assert snapshot.info.release == "8.0.0"


def test_cli_collect_and_analyze_host(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI collect and analyze --host work end-to-end with mocked paramiko."""
    monkeypatch.setattr(paramiko, "SSHClient", lambda: _FakeSSHClient(HEALTHY_DIR))
    runner = CliRunner()
    out_dir = tmp_path / "captured"
    res_collect = runner.invoke(
        app,
        ["collect", "--host", "192.168.122.50", "--user", "root", "--out", str(out_dir)],
    )
    assert res_collect.exit_code == 0
    assert (out_dir / "pidin.txt").is_file()

    monkeypatch.setattr(paramiko, "SSHClient", lambda: _FakeSSHClient(DEMO_DIR))
    html_out = tmp_path / "live.html"
    res_analyze = runner.invoke(
        app,
        ["analyze", "--host", "192.168.122.50", "--html", str(html_out), "--offline"],
    )
    assert res_analyze.exit_code == CRITICAL_EXIT
    assert html_out.is_file()
    assert "root@192.168.122.50" in html_out.read_text(encoding="utf-8")
