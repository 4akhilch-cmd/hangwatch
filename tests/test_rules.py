"""Tests for Hangwatch diagnostic rules against real samples and synthetic cases."""

from __future__ import annotations

from pathlib import Path

from hangwatch.model import ProcessCpu, RuleConfig, Snapshot, Thread
from hangwatch.parsers import (
    parse_buildfile,
    parse_hogs,
    parse_pidin,
    parse_pidin_info,
    parse_slog2,
)
from hangwatch.rules import run_all
from hangwatch.rules.deadlock import check_deadlocks
from hangwatch.rules.starvation import check_starvation

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"

DEADLOCK_PIDS = [1019906, 1019918]
HOG_PID = 1019925
MIN_CYCLE_EVIDENCE = 2


def _load_sample(sample_dir: Path) -> Snapshot:
    """Load a sample directory directly into a Snapshot for rule tests."""
    info = parse_pidin_info((sample_dir / "pidin_info.txt").read_text(encoding="utf-8"))
    threads = parse_pidin((sample_dir / "pidin.txt").read_text(encoding="utf-8"))
    cpu, hogs_ncpus = parse_hogs(
        (sample_dir / "hogs.txt").read_text(encoding="utf-8"),
        ncpus_hint=info.ncpus,
    )
    logs = parse_slog2((sample_dir / "slog2info.txt").read_text(encoding="utf-8"))
    build_entries = []
    for build_path in sorted(sample_dir.glob("*.build")):
        build_entries.extend(
            parse_buildfile(build_path.read_text(encoding="utf-8"), build_path.name)
        )
    return Snapshot(
        source=str(sample_dir),
        threads=threads,
        cpu=cpu,
        logs=logs,
        info=info,
        build_entries=build_entries,
        ncpus=max(info.ncpus, hogs_ncpus),
    )


def test_rules_on_demo_live() -> None:
    """demo_live must report 1 deadlock, 1 starvation, 1 cpu hog, and deadline-miss log."""
    snapshot = _load_sample(DEMO_DIR)
    findings = run_all(snapshot, RuleConfig())

    deadlocks = [f for f in findings if f.rule_id == "deadlock"]
    assert len(deadlocks) == 1
    assert deadlocks[0].severity == "critical"
    assert deadlocks[0].pids == DEADLOCK_PIDS
    assert len(deadlocks[0].evidence) >= MIN_CYCLE_EVIDENCE

    starvations = [f for f in findings if f.rule_id == "starvation"]
    assert len(starvations) == 1
    assert starvations[0].severity == "high"
    assert "sensor_loop" in starvations[0].title
    assert "telemetry_compress" in starvations[0].title
    assert starvations[0].pids == [HOG_PID]

    cpu_hogs = [f for f in findings if f.rule_id == "cpu_hog"]
    assert len(cpu_hogs) == 1
    assert cpu_hogs[0].severity == "medium"
    assert "hog_demo" in cpu_hogs[0].title
    assert cpu_hogs[0].pids == [HOG_PID]

    deadline_logs = [
        f for f in findings if f.rule_id == "log_anomaly" and "deadline miss" in f.title.lower()
    ]
    assert len(deadline_logs) == 1
    assert deadline_logs[0].severity == "medium"


def test_rules_on_healthy_zero_critical_or_high() -> None:
    """healthy capture must yield zero critical and zero high findings."""
    snapshot = _load_sample(HEALTHY_DIR)
    findings = run_all(snapshot, RuleConfig())
    severe = [f for f in findings if f.severity in {"critical", "high"}]
    assert severe == []


def test_reply_chain_without_cycle_not_reported() -> None:
    """Linear SEND/REPLY chain without a cycle must not trigger deadlock."""
    threads = [
        Thread(10, 1, "client", "main", 10, "r", "REPLY", "20", 20, "10 1 client"),
        Thread(20, 1, "server", "main", 10, "r", "REPLY", "30", 30, "20 1 server"),
        Thread(30, 1, "driver", "main", 10, "r", "RECEIVE", "1", 1, "30 1 driver"),
    ]
    snapshot = Snapshot(source="synthetic", threads=threads)
    assert check_deadlocks(snapshot) == []


def test_starvation_single_cpu_cross_process() -> None:
    """On a 1-CPU system, a hog in one process starves a READY thread in another."""
    threads = [
        Thread(100, 1, "ctrl", "ctrl_loop", 10, "r", "READY", "", None, "100 1 ctrl READY"),
        Thread(200, 1, "hog", "busy_spin", 60, "f", "RUNNING", "", None, "200 1 hog RUNNING"),
    ]
    cpu = [
        ProcessCpu(200, "hog", 1900, 95.0, 95.0, "100k 0%", 0.95, False),
    ]
    snapshot = Snapshot(source="synthetic", threads=threads, cpu=cpu, ncpus=1)
    findings = check_starvation(snapshot, RuleConfig())
    assert len(findings) == 1
    assert findings[0].pids == [100, 200]
