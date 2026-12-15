"""Tests for T4: ``hangwatch doctor``, ``analyze --format markdown``, and MCP lint/doctor tools."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from hangwatch.cli import app
from hangwatch.collect import SshTarget
from hangwatch.doctor import render_doctor_report, run_doctor
from hangwatch.mcp import HangwatchMcpServer

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "target" / "src"
SAMPLES = ROOT / "samples"
_EXPECTED_CHECKS = 6
_EXPECTED_LINT_BUGS = 4
_CRITICAL_EXIT = 2


class _FakeDoctorSsh:
    """Fake SSH client returning configurable command outputs for doctor probes."""

    def __init__(self, responses: dict[str, str], fail_connect: bool = False) -> None:
        self._responses = responses
        self._fail_connect = fail_connect
        self.closed = False

    def set_missing_host_key_policy(self, _policy: Any) -> None:
        return None

    def connect(self, hostname: str, **_kwargs: Any) -> None:
        _ = hostname
        if self._fail_connect:
            msg = "connection refused"
            raise OSError(msg)

    def exec_command(self, command: str) -> tuple[Any, Any, Any]:
        payload = self._responses.get(command, "").encode("utf-8")
        return (io.BytesIO(b""), io.BytesIO(payload), io.BytesIO(b""))

    def close(self) -> None:
        self.closed = True


def test_doctor_all_ok_and_failures_and_connect_error() -> None:
    """``run_doctor`` reports all 6 checks passing, partial failures with hints, and SSH errors."""
    ok_ssh = _FakeDoctorSsh(
        {
            "uname -a": "QNX qnxlens 8.0.0 x86_64\n",
            "id -u": "0\n",
            "which pidin": "/proc/boot/pidin\n",
            "cat /dev/hangwatch 2>/dev/null || true": '{"hangwatchd": 1, "nthreads": 120}\n',
            "slog2info | head -n 1": "Dec 15 05:00:00 hangwatchd started\n",
            "which hogs": "/system/bin/hogs\n",
        }
    )
    ok_rep = run_doctor(SshTarget(host="192.168.122.50"), client=ok_ssh)
    assert ok_rep.ok
    assert len(ok_rep.checks) == _EXPECTED_CHECKS
    assert ok_ssh.closed
    render_doctor_report(ok_rep)

    bad_ssh = _FakeDoctorSsh({"uname -a": "QNX 8.0.0\n", "id -u": "1000\n"})
    bad_rep = run_doctor(SshTarget(host="192.168.122.50"), client=bad_ssh)
    assert not bad_rep.ok
    by_name = {c.name: c for c in bad_rep.checks}
    assert not by_name["root"].ok and "root" in by_name["root"].fix
    assert not by_name["/dev/hangwatch"].ok and "hangwatchd" in by_name["/dev/hangwatch"].fix

    err_ssh = _FakeDoctorSsh({}, fail_connect=True)
    err_rep = run_doctor(SshTarget(host="192.168.122.50"), client=err_ssh)
    assert not err_rep.ok
    assert err_rep.checks[0].name == "ssh"


def test_analyze_format_markdown_and_mcp_lint_and_doctor(monkeypatch: Any) -> None:
    """``analyze --format markdown`` prints PR-ready Markdown; MCP exposes lint and doctor."""
    runner = CliRunner()
    res = runner.invoke(
        app,
        ["analyze", str(SAMPLES / "incident_bugs"), "--format", "markdown", "--offline"],
    )
    assert res.exit_code == _CRITICAL_EXIT
    assert "RELEASE GATE: BLOCKED" in res.stdout
    assert "| Severity |" in res.stdout

    server = HangwatchMcpServer()
    tools_resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert tools_resp is not None
    names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert {"lint", "doctor"}.issubset(names)

    lint_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "lint", "arguments": {"paths": [str(SRC_DIR)]}},
        }
    )
    assert lint_resp is not None
    lint_data = json.loads(lint_resp["result"]["content"][0]["text"])
    assert lint_data["count"] == _EXPECTED_LINT_BUGS

    fake_rep = run_doctor(
        SshTarget(host="192.168.122.50"),
        client=_FakeDoctorSsh({"uname -a": "QNX\n", "id -u": "0\n"}),
    )
    monkeypatch.setattr("hangwatch.mcp.run_doctor", lambda _target: fake_rep)
    doc_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "doctor", "arguments": {"host": "192.168.122.50"}},
        }
    )
    assert doc_resp is not None
    doc_data = json.loads(doc_resp["result"]["content"][0]["text"])
    assert doc_data["host"] == "192.168.122.50"
