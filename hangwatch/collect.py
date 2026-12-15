"""Snapshot collection from a local capture folder or a live QNX target over SSH."""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from hangwatch.model import BuildEntry, DaemonCycle, Snapshot, StartupScript, SystemInfo, Thread

if TYPE_CHECKING:
    import paramiko
from hangwatch.parsers import (
    parse_buildfile,
    parse_hangwatchd,
    parse_hogs,
    parse_pidin,
    parse_pidin_info,
    parse_slog2,
)
from hangwatch.parsers.buildfile import parse_startup_scripts

REMOTE_COMMANDS: dict[str, str] = {
    "pidin.txt": 'pidin -F "%a %b %28n %h %p %J %B"',
    "hogs.txt": "hogs -i 3 -s 2",
    "slog2info.txt": "slog2info",
    "pidin_info.txt": "pidin info",
}


@dataclass(frozen=True)
class SshTarget:
    """Connection parameters for collecting diagnostics from a QNX target over SSH."""

    host: str
    user: str = "root"
    key: Path | None = None
    port: int = 22
    timeout: float = 10.0


def _read_optional(path: Path) -> str:
    """Read UTF-8 text from ``path`` if it exists, otherwise return empty string."""
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _load_buildfiles(folder: Path) -> tuple[list[BuildEntry], list[StartupScript]]:
    """Parse all ``*.build`` files and startup script blocks in ``folder``."""
    entries: list[BuildEntry] = []
    scripts: list[StartupScript] = []
    for build_path in sorted(folder.glob("*.build")):
        text = build_path.read_text(encoding="utf-8", errors="replace")
        entries.extend(parse_buildfile(text, build_path.name))
        scripts.extend(parse_startup_scripts(text, build_path.name))
    return entries, scripts


def _infer_capture_time(last_log_ts: str, daemon_uptime_ms: int) -> str:
    """Return capture timestamp from newest slog2 event or hangwatchd JSON, never file mtime."""
    if last_log_ts:
        return last_log_ts
    if daemon_uptime_ms > 0:
        return f"uptime {daemon_uptime_ms // 1000} s"
    return "unknown"


_INDEXED_PIDIN_RE = re.compile(r"^pidin_(\d+)\.txt$")
_INDEXED_DAEMON_RE = re.compile(r"^hangwatch_(\d+)\.json$")


def _load_daemon_snapshots(
    folder: Path,
) -> tuple[list[list[Thread]], list[DaemonCycle], int, int, str]:
    """Load ``hangwatch_1.json..N`` or ``hangwatch.json`` if present."""
    indexed: list[tuple[int, Path]] = []
    for path in folder.iterdir():
        if not path.is_file():
            continue
        match = _INDEXED_DAEMON_RE.match(path.name)
        if match:
            indexed.append((int(match.group(1)), path))
    paths = [p for _, p in sorted(indexed)] if indexed else [folder / "hangwatch.json"]
    frames: list[list[Thread]] = []
    cycles: list[DaemonCycle] = []
    ncpus = 1
    uptime_ms = 0
    trace_path = ""
    for path in paths:
        parsed = parse_hangwatchd(_read_optional(path), source_file=path.as_posix())
        if parsed is None:
            continue
        frames.append(parsed.threads)
        cycles = parsed.cycles
        ncpus = max(ncpus, parsed.ncpus)
        uptime_ms = max(uptime_ms, parsed.uptime_ms)
        if parsed.trace:
            trace_path = parsed.trace
    return frames, cycles, ncpus, uptime_ms, trace_path


def _load_thread_snapshots(folder: Path) -> list[list[Thread]]:
    """Load ``pidin_1.txt..pidin_N.txt`` if present, else single ``pidin.txt``."""
    indexed: list[tuple[int, Path]] = []
    for path in folder.iterdir():
        if not path.is_file():
            continue
        match = _INDEXED_PIDIN_RE.match(path.name)
        if match:
            indexed.append((int(match.group(1)), path))
    if indexed:
        indexed.sort(key=lambda item: item[0])
        return [
            parse_pidin(_read_optional(path), source_file=path.as_posix()) for _, path in indexed
        ]
    pidin_path = folder / "pidin.txt"
    single = parse_pidin(_read_optional(pidin_path), source_file=pidin_path.as_posix())
    return [single] if single else []


def _overlay(base: list[Thread], daemon: list[Thread]) -> list[Thread]:
    """Replace pidin rows with the richer daemon rows (mutex owner, exact blocking) by pid/tid."""
    by_key = {(t.pid, t.tid): t for t in daemon}
    merged = [by_key.pop((t.pid, t.tid), t) for t in base]
    return merged + list(by_key.values())


def _merge_frames(pidin: list[list[Thread]], daemon: list[list[Thread]]) -> list[list[Thread]]:
    """Daemon JSON lists only blocked/starved threads, so lay it over the full pidin table."""
    if not daemon:
        return pidin
    if not pidin:
        return daemon
    return [_overlay(frame, daemon[min(i, len(daemon) - 1)]) for i, frame in enumerate(pidin)]


def load_snapshot(folder: Path) -> Snapshot:
    """Load and parse a QNX diagnostic capture folder into a :class:`Snapshot`."""
    info_text = _read_optional(folder / "pidin_info.txt")
    info = parse_pidin_info(info_text) if info_text else SystemInfo()
    daemon_frames, daemon_cycles, daemon_ncpus, daemon_uptime, daemon_trace = (
        _load_daemon_snapshots(folder)
    )
    thread_snapshots = _merge_frames(_load_thread_snapshots(folder), daemon_frames)
    threads = thread_snapshots[-1] if thread_snapshots else []
    hogs_path = folder / "hogs.txt"
    slog_path = folder / "slog2info.txt"
    cpu, hogs_ncpus = parse_hogs(
        _read_optional(hogs_path),
        ncpus_hint=max(info.ncpus, daemon_ncpus),
        source_file=hogs_path.as_posix(),
    )
    logs = parse_slog2(_read_optional(slog_path), source_file=slog_path.as_posix())
    build_entries, startup_scripts = _load_buildfiles(folder)
    ncpus = max(info.ncpus, hogs_ncpus, daemon_ncpus)
    last_ts = logs[-1].timestamp if logs else ""
    bin_dir = folder / "bin"
    symbol_binaries = (
        {p.name: p for p in sorted(bin_dir.iterdir()) if p.is_file()} if bin_dir.is_dir() else {}
    )
    return Snapshot(
        source=folder.as_posix(),
        threads=threads,
        cpu=cpu,
        logs=logs,
        info=info,
        build_entries=build_entries,
        startup_scripts=startup_scripts,
        ncpus=ncpus,
        capture_time=_infer_capture_time(last_ts, daemon_uptime),
        thread_snapshots=thread_snapshots,
        daemon_cycles=daemon_cycles,
        has_daemon=bool(daemon_frames),
        symbol_binaries=symbol_binaries,
        trace_path=daemon_trace,
    )


class SshClientProtocol(Protocol):
    """Minimal SSH client interface satisfied by ``paramiko.SSHClient`` and test doubles."""

    def set_missing_host_key_policy(self, policy: Any) -> None:
        """Configure host key policy."""

    def connect(self, hostname: str, **kwargs: Any) -> None:
        """Open an SSH session."""

    def exec_command(self, command: str) -> tuple[Any, Any, Any]:
        """Run a remote command and return ``(stdin, stdout, stderr)``."""

    def close(self) -> None:
        """Close the SSH connection."""


def _run_remote_command(
    client: SshClientProtocol | paramiko.SSHClient,
    command: str,
) -> str:
    """Execute ``command`` on an open SSH client and return decoded stdout."""
    _, stdout, _ = client.exec_command(command)
    raw_bytes: bytes = stdout.read()
    return raw_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n")


def collect_ssh(
    target: SshTarget,
    out_dir: Path,
    client: SshClientProtocol | None = None,
) -> Snapshot:
    """Capture QNX diagnostics over SSH into ``out_dir`` and return a :class:`Snapshot`."""
    paramiko_mod: Any = importlib.import_module("paramiko")
    out_dir.mkdir(parents=True, exist_ok=True)
    ssh: SshClientProtocol | paramiko.SSHClient = (
        client if client is not None else paramiko_mod.SSHClient()
    )
    ssh.set_missing_host_key_policy(paramiko_mod.AutoAddPolicy())
    key_path = str(target.key.expanduser()) if target.key is not None else None
    try:
        ssh.connect(
            hostname=target.host,
            port=target.port,
            username=target.user,
            key_filename=key_path,
            timeout=target.timeout,
        )
        for filename, command in REMOTE_COMMANDS.items():
            output = _run_remote_command(ssh, command)
            (out_dir / filename).write_text(output, encoding="utf-8")
    finally:
        ssh.close()
    snapshot = load_snapshot(out_dir)
    snapshot.source = f"{target.user}@{target.host}"
    return snapshot
