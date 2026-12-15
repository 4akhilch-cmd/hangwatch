"""Core data models for Hangwatch snapshots and diagnostic findings."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Severity = Literal["critical", "high", "medium", "low"]

SEVERITY_ORDER: dict[Severity, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
}


@dataclass(frozen=True)
class Thread:
    """Single thread entry parsed from ``pidin`` or ``hangwatchd`` JSON output."""

    pid: int
    tid: int
    process_name: str
    thread_name: str
    prio: int
    policy: str
    state: str
    blocked_raw: str
    blocked_int: int | None
    raw_line: str
    blocked_tid: int | None = None
    mutex_owner_tid: int | None = None
    sync_addr: str = ""
    sync_obj: str = ""
    sync_off: str = ""
    blocked_ms: int = 0
    ready_scans: int = 0  # hangwatchd: consecutive scans READY with no CPU progress
    owner_source: str = ""  # where mutex_owner_tid came from: "daemon" or "pidin"
    source_ref: str = ""


@dataclass(frozen=True)
class DaemonCycle:
    """Cycle summary emitted by the on-target ``hangwatchd`` resource manager."""

    kind: str
    members: list[tuple[int, int]]
    seen: int
    source_ref: str = ""


@dataclass(frozen=True)
class ProcessCpu:
    """Per-process CPU usage entry parsed from the last ``hogs`` iteration."""

    pid: int
    name: str
    msec: int
    pids_pct: float
    sys_pct: float
    memory: str
    cpu_equiv: float
    is_idle: bool
    source_ref: str = ""


@dataclass(frozen=True)
class LogEvent:
    """Single ``slog2info`` log event."""

    timestamp: str
    bufset: str
    pid: int | None
    buffer: str
    code: int
    message: str
    raw_line: str
    source_ref: str = ""


@dataclass(frozen=True)
class SystemInfo:
    """Target metadata parsed from ``pidin info``."""

    cpu: str = ""
    release: str = ""
    freemem: str = ""
    boottime: str = ""
    ncpus: int = 1


@dataclass(frozen=True)
class BuildEntry:
    """Single file or link entry parsed from a QNX ``.build`` file."""

    image_path: str
    host_path: str
    entry_type: str
    perms: str | None
    source_file: str
    line_no: int


@dataclass(frozen=True)
class StartupScript:
    """Inline startup or post-start script block parsed from a QNX ``.build`` file."""

    source_file: str
    start_line: int
    lines: list[tuple[int, str]]


@dataclass
class Finding:
    """Diagnostic finding emitted by an analysis rule."""

    rule_id: str
    severity: Severity
    title: str
    evidence: list[str]
    explanation: str
    fix: str
    pids: list[int] = field(default_factory=list)
    persistence: str = ""
    root_blocker: str = ""
    daemon_note: str = ""
    source_refs: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ReportOptions:
    """Rendering options shared by terminal and HTML reports."""

    mode: str = "offline"
    ai_explanation: str | None = None
    show_all: bool = False


@dataclass
class RuleConfig:
    """Configuration parameters for diagnostic rules."""

    cpu_threshold: float = 0.8
    log_repeat_threshold: int = 5
    binaries: list[Path] = field(default_factory=list)
    include_all: bool = False


@dataclass
class Snapshot:
    """Complete parsed diagnostic snapshot from a QNX target."""

    source: str
    threads: list[Thread] = field(default_factory=list)
    cpu: list[ProcessCpu] = field(default_factory=list)
    logs: list[LogEvent] = field(default_factory=list)
    info: SystemInfo = field(default_factory=SystemInfo)
    build_entries: list[BuildEntry] = field(default_factory=list)
    startup_scripts: list[StartupScript] = field(default_factory=list)
    ncpus: int = 1
    capture_time: str = ""
    thread_snapshots: list[list[Thread]] = field(default_factory=list)
    interval_s: float = 2.0
    daemon_cycles: list[DaemonCycle] = field(default_factory=list)
    has_daemon: bool = False
    symbol_binaries: dict[str, Path] = field(default_factory=dict)
    trace_path: str = ""

    def process_name_for_pid(self, pid: int) -> str:
        """Return the process name for ``pid`` from ``pidin`` threads, or fallback."""
        for thread in self.threads:
            if thread.pid == pid:
                return thread.process_name
        for proc in self.cpu:
            if proc.pid == pid and not proc.is_idle:
                return proc.name
        return f"pid:{pid}"

    def process_basename_for_pid(self, pid: int) -> str:
        """Return the process basename for ``pid`` for concise finding titles."""
        full = self.process_name_for_pid(pid)
        return Path(full).name or full
