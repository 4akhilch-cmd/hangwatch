"""Live SSH watch loop with Rich status view and SHA-256 incident bundle freezing."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import paramiko
from rich.console import Console
from rich.table import Table

from hangwatch.collect import REMOTE_COMMANDS, SshClientProtocol, SshTarget, load_snapshot
from hangwatch.explain import explain_findings
from hangwatch.model import Finding, RuleConfig, Snapshot
from hangwatch.parsers.pidin import parse_pidin
from hangwatch.report import ReportOptions, render_html_report
from hangwatch.rules import run_all

_DAEMON_CMD = "cat /dev/hangwatch/snapshot 2>/dev/null || true"


@dataclass(frozen=True)
class WatchConfig:
    """Configuration for ``hangwatch watch``."""

    target: SshTarget
    interval: float = 2.0
    out_dir: Path = Path("incidents")
    persist_polls: int = 3
    once: bool = False


@dataclass
class _PollFrame:
    """Raw text captured during a single watch poll."""

    pidin_text: str
    daemon_json: str


def _exec_text(client: SshClientProtocol | paramiko.SSHClient, cmd: str) -> str:
    """Run ``cmd`` on an open SSH client and decode stdout."""
    _, stdout, _ = client.exec_command(cmd)
    raw: bytes = stdout.read()
    return raw.decode("utf-8", errors="replace")


def _open_ssh(
    target: SshTarget,
    client: SshClientProtocol | None = None,
) -> SshClientProtocol | paramiko.SSHClient:
    """Open and return a connected SSH client."""
    ssh: SshClientProtocol | paramiko.SSHClient = (
        client if client is not None else paramiko.SSHClient()
    )
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    key_path = str(target.key.expanduser()) if target.key is not None else None
    ssh.connect(
        hostname=target.host,
        port=target.port,
        username=target.user,
        key_filename=key_path,
        timeout=target.timeout,
    )
    return ssh


def _write_manifest(bundle_dir: Path) -> Path:
    """Write ``MANIFEST.sha256`` with SHA-256 digests of every file in ``bundle_dir``."""
    lines: list[str] = []
    for path in sorted(bundle_dir.iterdir()):
        if not path.is_file() or path.name == "MANIFEST.sha256":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.name}")
    manifest = bundle_dir / "MANIFEST.sha256"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def _freeze_bundle(
    ssh: SshClientProtocol | paramiko.SSHClient,
    cfg: WatchConfig,
    frames: list[_PollFrame],
    rule_id: str,
) -> Path:
    """Capture full diagnostics and write a frozen SHA-256 incident bundle."""
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    bundle_dir = cfg.out_dir / f"{stamp}-{rule_id}"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    for idx, frame in enumerate(frames, start=1):
        (bundle_dir / f"pidin_{idx}.txt").write_text(frame.pidin_text, encoding="utf-8")
        if frame.daemon_json.strip():
            (bundle_dir / f"hangwatch_{idx}.json").write_text(frame.daemon_json, encoding="utf-8")
    for name in ("hogs.txt", "slog2info.txt", "pidin_info.txt"):
        (bundle_dir / name).write_text(_exec_text(ssh, REMOTE_COMMANDS[name]), encoding="utf-8")
    snapshot = load_snapshot(bundle_dir)
    snapshot.source = f"{cfg.target.user}@{cfg.target.host}"
    snapshot.interval_s = cfg.interval
    findings = run_all(snapshot, RuleConfig())
    mode, ai_text = explain_findings(snapshot, findings, offline=True)
    payload = {"source": snapshot.source, "findings": [asdict(f) for f in findings]}
    (bundle_dir / "findings.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    html = render_html_report(snapshot, findings, ReportOptions(mode=mode, ai_explanation=ai_text))
    (bundle_dir / "report.html").write_text(html, encoding="utf-8")
    _write_manifest(bundle_dir)
    return bundle_dir


def _render_poll_table(console: Console, poll_num: int, findings: list[Finding]) -> None:
    """Print a compact Rich status table for the current watch poll."""
    table = Table(title=f"Hangwatch Live Poll #{poll_num}", show_lines=False)
    table.add_column("Severity", width=10)
    table.add_column("Rule", width=18)
    table.add_column("Title")
    if not findings:
        table.add_row("OK", "-", "No hangs or starvation detected")
    else:
        for finding in findings:
            table.add_row(finding.severity.upper(), finding.rule_id, finding.title)
    console.print(table)


def _update_streaks(
    streaks: dict[tuple[str, tuple[int, ...]], int], findings: list[Finding]
) -> str:
    """Update consecutive poll counts for critical/high findings; return rule_id if triggered."""
    active_keys = {
        (f.rule_id, tuple(sorted(f.pids))) for f in findings if f.severity in {"critical", "high"}
    }
    for key in list(streaks):
        if key not in active_keys:
            del streaks[key]
    for key in active_keys:
        streaks[key] = streaks.get(key, 0) + 1
    return next((key[0] for key in active_keys), "")


def watch_target(
    cfg: WatchConfig,
    client: SshClientProtocol | None = None,
    console: Console | None = None,
    max_polls: int | None = None,
) -> Path | None:
    """Poll a live QNX target over SSH and freeze an incident bundle on persistent hangs."""
    out = console or Console()
    ssh = _open_ssh(cfg.target, client=client)
    frames: list[_PollFrame] = []
    streaks: dict[tuple[str, tuple[int, ...]], int] = {}
    poll_num = 0
    try:
        while True:
            poll_num += 1
            pidin_text = _exec_text(ssh, REMOTE_COMMANDS["pidin.txt"])
            daemon_json = _exec_text(ssh, _DAEMON_CMD)
            frames.append(_PollFrame(pidin_text=pidin_text, daemon_json=daemon_json))
            snap = Snapshot(
                source=f"{cfg.target.user}@{cfg.target.host}",
                threads=parse_pidin(pidin_text),
            )
            findings = run_all(snap, RuleConfig())
            _render_poll_table(out, poll_num, findings)
            _update_streaks(streaks, findings)
            triggered = next(
                (rule_id for (rule_id, _), count in streaks.items() if count >= cfg.persist_polls),
                None,
            )
            if triggered is not None:
                bundle = _freeze_bundle(ssh, cfg, frames[-cfg.persist_polls :], triggered)
                out.print(f"[bold red]Incident frozen:[/bold red] {bundle}")
                return bundle
            if cfg.once or (max_polls is not None and poll_num >= max_polls):
                return None
            time.sleep(cfg.interval)
    finally:
        ssh.close()
