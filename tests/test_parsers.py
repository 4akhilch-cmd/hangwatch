"""Tests for all Hangwatch parsers against real QNX 8.0 captures."""

from __future__ import annotations

from pathlib import Path

from hangwatch.parsers import (
    parse_buildfile,
    parse_elf_needed,
    parse_hogs,
    parse_pidin,
    parse_pidin_info,
    parse_slog2,
)

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"

MIN_THREADS = 100
DEADLOCK_THREAD_COUNT = 2
SENSOR_PRIO = 10
HOG_PRIO = 60
EXPECTED_NCPUS = 2
FALLBACK_NCPUS = 4
HOG_PID = 1019925
RANDOM_PID = 131081
CPU_THRESHOLD = 0.8
MIN_SLOG_EVENTS = 50
MIN_HOG_SLOG_EVENTS = 5


def test_parse_pidin_demo_live() -> None:
    """Parse real demo_live pidin output and verify key threads."""
    threads = parse_pidin((DEMO_DIR / "pidin.txt").read_text(encoding="utf-8"))
    assert len(threads) > MIN_THREADS

    deadlock = [t for t in threads if "deadlock_demo" in t.process_name]
    assert len(deadlock) == DEADLOCK_THREAD_COUNT
    pids = {t.pid for t in deadlock}
    for thread in deadlock:
        assert thread.state == "SEND"
        assert thread.blocked_int in pids
        assert thread.blocked_int != thread.pid

    sensor = next(t for t in threads if t.thread_name == "sensor_loop")
    assert sensor.state == "READY"
    assert sensor.prio == SENSOR_PRIO
    assert sensor.policy == "r"

    hog = next(t for t in threads if t.thread_name == "telemetry_compress")
    assert hog.state == "RUNNING"
    assert hog.prio == HOG_PRIO
    assert hog.policy == "f"


def test_parse_pidin_healthy_and_edge_cases() -> None:
    """Parse healthy pidin and verify empty / headerless handling."""
    threads = parse_pidin((HEALTHY_DIR / "pidin.txt").read_text(encoding="utf-8"))
    assert len(threads) > MIN_THREADS
    assert parse_pidin("") == []
    assert parse_pidin("no header here\n123 1 foo\n") == []


def test_parse_hogs_demo_live() -> None:
    """Parse real hogs.txt last block and compute cpu_equiv with ncpus=2."""
    entries, ncpus = parse_hogs((DEMO_DIR / "hogs.txt").read_text(encoding="utf-8"))
    assert ncpus == EXPECTED_NCPUS
    hog_proc = next(p for p in entries if p.pid == HOG_PID)
    assert hog_proc.cpu_equiv >= CPU_THRESHOLD
    assert not hog_proc.is_idle
    idle_rows = [p for p in entries if p.is_idle]
    assert len(idle_rows) == EXPECTED_NCPUS


def test_parse_hogs_healthy_and_empty() -> None:
    """Parse healthy hogs.txt and verify no high CPU process."""
    entries, ncpus = parse_hogs((HEALTHY_DIR / "hogs.txt").read_text(encoding="utf-8"))
    assert ncpus == EXPECTED_NCPUS
    assert all(p.cpu_equiv < CPU_THRESHOLD for p in entries if not p.is_idle)
    empty_entries, fallback_cpus = parse_hogs("", ncpus_hint=FALLBACK_NCPUS)
    assert empty_entries == []
    assert fallback_cpus == FALLBACK_NCPUS


def test_parse_slog2_demo_live() -> None:
    """Parse real slog2info.txt and verify deadline miss lines."""
    events = parse_slog2((DEMO_DIR / "slog2info.txt").read_text(encoding="utf-8"))
    assert len(events) >= MIN_SLOG_EVENTS
    hog_events = [e for e in events if e.bufset == "lens_hog" and "deadline miss" in e.message]
    assert len(hog_events) >= MIN_HOG_SLOG_EVENTS
    assert any(e.pid == HOG_PID for e in hog_events)

    synthetic = (
        "Dec 14 18:48:35.170               random.131081..0                  low*     0  "
        "random: Failed to open seed file\n"
    )
    dotted = parse_slog2(synthetic)
    assert len(dotted) == 1
    assert dotted[0].bufset == "random"
    assert dotted[0].pid == RANDOM_PID


def test_parse_pidin_info() -> None:
    """Parse real pidin_info.txt for release, memory, and CPU count."""
    info = parse_pidin_info((DEMO_DIR / "pidin_info.txt").read_text(encoding="utf-8"))
    assert info.cpu == "X86_64"
    assert info.release == "8.0.0"
    assert info.freemem == "860MB/1023MB"
    assert info.ncpus == EXPECTED_NCPUS
    assert "Dec 14" in info.boottime


def test_parse_buildfiles() -> None:
    """Parse real ifs.build and system.build files."""
    ifs = parse_buildfile((DEMO_DIR / "ifs.build").read_text(encoding="utf-8"), "ifs.build")
    sys_b = parse_buildfile((DEMO_DIR / "system.build").read_text(encoding="utf-8"), "system.build")
    all_entries = ifs + sys_b
    basenames = {Path(e.image_path).name for e in all_entries}
    assert "libslog2.so.1" in basenames
    assert "libc.so.6" in basenames
    hog_entry = next(e for e in sys_b if e.image_path == "bin/hog_demo")
    assert hog_entry.perms == "0755"
    assert hog_entry.entry_type == "file"


def test_parse_elf_needed() -> None:
    """Extract DT_NEEDED libraries from real QNX demo ELF binaries."""
    hog_libs = parse_elf_needed(DEMO_DIR / "bin" / "hog_demo")
    assert "libslog2.so.1" in hog_libs
    assert "libc.so.6" in hog_libs
    deadlock_libs = parse_elf_needed(DEMO_DIR / "bin" / "deadlock_demo")
    assert "libc.so.6" in deadlock_libs
