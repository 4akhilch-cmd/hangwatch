"""One-shot QNX 8.0 target readiness checker (``hangwatch doctor --host IP``)."""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from typing import Any

from hangwatch.collect import SshClientProtocol, SshTarget
from hangwatch.watch import _exec_text, _open_ssh


@dataclass(frozen=True)
class DoctorCheck:
    """Single target readiness probe result with an actionable fix hint."""

    name: str
    ok: bool
    detail: str
    fix: str = ""


@dataclass(frozen=True)
class DoctorReport:
    """Aggregated readiness report for a QNX 8.0 target."""

    host: str
    checks: list[DoctorCheck]
    ok: bool


def _probe_daemon(raw: str) -> DoctorCheck:
    """Validate ``/dev/hangwatch`` JSON payload and daemon protocol version."""
    text = raw.strip()
    if not text:
        return DoctorCheck(
            name="/dev/hangwatch",
            ok=False,
            detail="not present or empty",
            fix="Start hangwatchd on the target: /system/bin/hangwatchd -t 2 &",
        )
    try:
        data: Any = json.loads(text)
    except json.JSONDecodeError:
        return DoctorCheck(
            name="/dev/hangwatch",
            ok=False,
            detail="invalid JSON response",
            fix="Restart hangwatchd and verify /dev/hangwatch is readable.",
        )
    ver = data.get("hangwatchd", "?")
    return DoctorCheck(
        name="/dev/hangwatch",
        ok=True,
        detail=f"hangwatchd v{ver} ({data.get('nthreads', '?')} threads)",
    )


def _run_probes(ssh: Any) -> list[DoctorCheck]:
    """Execute individual readiness probes over an already-connected SSH session."""
    uname = _exec_text(ssh, "uname -a").strip()
    uid = _exec_text(ssh, "id -u").strip()
    pidin_bin = _exec_text(ssh, "which pidin").strip()
    daemon = _probe_daemon(_exec_text(ssh, "cat /dev/hangwatch 2>/dev/null || true"))
    slog = _exec_text(ssh, "slog2info | head -n 1").strip()
    hogs_bin = _exec_text(ssh, "which hogs").strip()
    return [
        DoctorCheck("ssh", bool(uname), uname or "no output", "" if uname else "Check SSH shell."),
        DoctorCheck(
            "root",
            uid == "0",
            f"uid={uid or 'unknown'}",
            "" if uid == "0" else "Connect as root (reading /proc/<pid>/as requires root).",
        ),
        DoctorCheck(
            "pidin",
            bool(pidin_bin),
            pidin_bin or "not found",
            "" if pidin_bin else "Include pidin in your QNX image buildfile.",
        ),
        daemon,
        DoctorCheck(
            "slog2info",
            bool(slog),
            "readable" if slog else "empty or unreadable",
            "" if slog else "Ensure slogger2 is running and slog2info is in PATH.",
        ),
        DoctorCheck(
            "hogs",
            bool(hogs_bin),
            hogs_bin or "not found",
            "" if hogs_bin else "Include hogs in your QNX image buildfile.",
        ),
    ]


def run_doctor(
    target: SshTarget,
    client: SshClientProtocol | None = None,
) -> DoctorReport:
    """Run all QNX 8.0 readiness probes against ``target`` over SSH."""
    try:
        ssh = _open_ssh(target, client=client)
    except OSError as exc:
        err = DoctorCheck(
            name="ssh",
            ok=False,
            detail=str(exc),
            fix=f"Verify network route and SSH key for {target.user}@{target.host}.",
        )
        return DoctorReport(host=target.host, checks=[err], ok=False)
    try:
        checks = _run_probes(ssh)
    finally:
        ssh.close()
    return DoctorReport(host=target.host, checks=checks, ok=all(c.ok for c in checks))


def render_doctor_report(report: DoctorReport) -> None:
    """Render a Rich checklist table for ``hangwatch doctor``."""
    console_mod: Any = importlib.import_module("rich.console")
    table_mod: Any = importlib.import_module("rich.table")
    console = console_mod.Console()
    table = table_mod.Table(title=f"Hangwatch Target Doctor ({report.host})", expand=True)
    table.add_column("Check", width=16, no_wrap=True)
    table.add_column("Status", width=8, no_wrap=True)
    table.add_column("Detail", ratio=1)
    table.add_column("Fix Hint", ratio=1)
    for chk in report.checks:
        status = "[bold green]OK[/bold green]" if chk.ok else "[bold red]FAIL[/bold red]"
        table.add_row(chk.name, status, chk.detail, chk.fix or "-")
    console.print(table)
