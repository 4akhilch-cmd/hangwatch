"""Tests for multi-snapshot persistence, watch loop, and frozen incident bundles."""

from __future__ import annotations

import hashlib
import json
import shutil
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any

import paramiko
import pytest
from rich.console import Console
from typer.testing import CliRunner

from hangwatch.cli import app
from hangwatch.collect import REMOTE_COMMANDS, SshTarget, load_snapshot
from hangwatch.model import RuleConfig
from hangwatch.rules import run_all
from hangwatch.watch import WatchConfig, watch_target

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"
INCIDENT_DIR = ROOT / "samples" / "incident_bugs"
MIN_BUNDLE_FILES = 8


class _SequencedSSHClient:
    """Mock SSH client serving a sequence of pidin captures plus static hogs/slog2/info."""

    def __init__(self, pidin_sequence: list[Path], base_dir: Path) -> None:
        self.pidin_sequence = pidin_sequence
        self.base_dir = base_dir
        self.poll_index = 0
        self.closed = False

    def set_missing_host_key_policy(self, policy: object) -> None:
        del policy

    def connect(self, **kwargs: Any) -> None:
        del kwargs

    def exec_command(self, command: str) -> tuple[BytesIO, BytesIO, BytesIO]:
        if command == REMOTE_COMMANDS["pidin.txt"]:
            idx = min(self.poll_index, len(self.pidin_sequence) - 1)
            self.poll_index += 1
            return BytesIO(), BytesIO(self.pidin_sequence[idx].read_bytes()), BytesIO()
        for filename, expected_cmd in REMOTE_COMMANDS.items():
            if command == expected_cmd:
                return BytesIO(), BytesIO((self.base_dir / filename).read_bytes()), BytesIO()
        return BytesIO(), BytesIO(b""), BytesIO()

    def close(self) -> None:
        self.closed = True


def _copy_meta(src: Path, dst: Path) -> None:
    """Copy non-pidin sample files into a temporary multi-snapshot directory."""
    for name in ("hogs.txt", "slog2info.txt", "pidin_info.txt"):
        shutil.copy2(src / name, dst / name)


def test_persistent_multi_snapshot_keeps_critical(tmp_path: Path) -> None:
    """Deadlock present in 3/3 snapshots remains critical with persistence label."""
    _copy_meta(DEMO_DIR, tmp_path)
    for idx in (1, 2, 3):
        shutil.copy2(DEMO_DIR / "pidin.txt", tmp_path / f"pidin_{idx}.txt")

    snapshot = load_snapshot(tmp_path)
    findings = run_all(snapshot, RuleConfig())
    deadlock = next(f for f in findings if f.rule_id == "deadlock")
    assert deadlock.severity == "critical"
    assert deadlock.persistence == "3/3 snapshots over 4 s"


def test_transient_multi_snapshot_downgrades_severity(tmp_path: Path) -> None:
    """Deadlock seen in only 1/3 snapshots is downgraded to high and marked transient."""
    _copy_meta(HEALTHY_DIR, tmp_path)
    shutil.copy2(DEMO_DIR / "pidin.txt", tmp_path / "pidin_1.txt")
    shutil.copy2(HEALTHY_DIR / "pidin.txt", tmp_path / "pidin_2.txt")
    shutil.copy2(HEALTHY_DIR / "pidin.txt", tmp_path / "pidin_3.txt")

    snapshot = load_snapshot(tmp_path)
    findings = run_all(snapshot, RuleConfig())
    deadlock = next(f for f in findings if f.rule_id == "deadlock")
    assert deadlock.severity == "high"
    assert deadlock.persistence.startswith("transient (1/3 snapshots")


def test_watch_freezes_incident_bundle_after_three_polls(tmp_path: Path) -> None:
    """Watch freezes a SHA-256 verified incident bundle after 3 consecutive deadlock polls."""
    client = _SequencedSSHClient([DEMO_DIR / "pidin.txt"] * 3, DEMO_DIR)
    cfg = WatchConfig(
        target=SshTarget(host="192.168.122.50"),
        interval=0.0,
        out_dir=tmp_path / "incidents",
        persist_polls=3,
    )
    bundle = watch_target(cfg, client=client, console=Console(quiet=True))
    assert client.closed
    assert bundle is not None
    assert bundle.is_dir()
    assert bundle.name.endswith("-deadlock")
    for expected in (
        "pidin_1.txt",
        "pidin_2.txt",
        "pidin_3.txt",
        "hogs.txt",
        "slog2info.txt",
        "pidin_info.txt",
        "findings.json",
        "report.html",
        "MANIFEST.sha256",
    ):
        assert (bundle / expected).is_file()

    manifest_lines = (bundle / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines()
    assert len(manifest_lines) >= MIN_BUNDLE_FILES
    for line in manifest_lines:
        digest, filename = line.split("  ", 1)
        actual = hashlib.sha256((bundle / filename).read_bytes()).hexdigest()
        assert digest == actual


def test_watch_once_cli_with_mocked_ssh(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI ``hangwatch watch --once`` runs one poll and exits 0."""
    monkeypatch.setattr(
        paramiko,
        "SSHClient",
        lambda: _SequencedSSHClient([HEALTHY_DIR / "pidin.txt"], HEALTHY_DIR),
    )
    runner = CliRunner()
    res = runner.invoke(
        app,
        ["watch", "--host", "192.168.122.50", "--out", str(tmp_path / "inc"), "--once"],
    )
    assert res.exit_code == 0


class _IncidentSSHClient:
    """Mock SSH client serving real incident_bugs pidin, hangwatchd JSON, and hogs."""

    def __init__(self, sample_dir: Path) -> None:
        self.sample_dir = sample_dir
        self.pidin_idx = 0
        self.daemon_idx = 0
        self.closed = False

    def set_missing_host_key_policy(self, policy: object) -> None:
        del policy

    def connect(self, **kwargs: Any) -> None:
        del kwargs

    def exec_command(self, command: str) -> tuple[BytesIO, BytesIO, BytesIO]:
        if command == REMOTE_COMMANDS["pidin.txt"]:
            self.pidin_idx = min(self.pidin_idx + 1, 3)
            data = (self.sample_dir / f"pidin_{self.pidin_idx}.txt").read_bytes()
            return BytesIO(), BytesIO(data), BytesIO()
        if "/dev/hangwatch" in command:
            self.daemon_idx = min(self.daemon_idx + 1, 3)
            data = (self.sample_dir / f"hangwatch_{self.daemon_idx}.json").read_bytes()
            return BytesIO(), BytesIO(data), BytesIO()
        if command.startswith("hogs"):
            return BytesIO(), BytesIO((self.sample_dir / "hogs.txt").read_bytes()), BytesIO()
        for filename, expected_cmd in REMOTE_COMMANDS.items():
            if command == expected_cmd:
                return BytesIO(), BytesIO((self.sample_dir / filename).read_bytes()), BytesIO()
        return BytesIO(), BytesIO(b""), BytesIO()

    def close(self) -> None:
        self.closed = True


def test_watch_incident_bugs_live_detects_all_three_rules(tmp_path: Path) -> None:
    """Live watch against real incident_bugs detects IPC, mutex, and starvation."""
    buf = StringIO()
    console = Console(file=buf, force_terminal=False, width=120)
    client = _IncidentSSHClient(INCIDENT_DIR)
    cfg = WatchConfig(
        target=SshTarget(host="192.168.122.50"),
        interval=0.0,
        out_dir=tmp_path / "incidents",
        persist_polls=3,
    )
    bundle = watch_target(cfg, client=client, console=console)
    assert client.closed
    assert bundle is not None

    live_output = buf.getvalue()
    assert "deadlock" in live_output
    assert "mutex_deadlock" in live_output
    assert "starvation" in live_output

    saved = json.loads((bundle / "findings.json").read_text(encoding="utf-8"))
    rule_ids = {f["rule_id"] for f in saved["findings"]}
    assert {"deadlock", "mutex_deadlock", "starvation"}.issubset(rule_ids)
    assert (bundle / "hangwatch_1.json").is_file()
    assert (bundle / "hangwatch_3.json").is_file()
