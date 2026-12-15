"""Tests for QL7 T3: full-system QNX 8.0 noise measurement with zero system false alarms."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
_MIN_CAPTURES = 8
_MIN_PROCESSES = 15
_MIN_THREADS = 100


def _load_system_noise() -> Any:
    """Import ``scripts/system_noise.py`` directly by path without mutating ``sys.path``."""
    spec = importlib.util.spec_from_file_location(
        "system_noise", ROOT / "scripts" / "system_noise.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["system_noise"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_system_noise_across_all_incident_captures() -> None:
    """Every published incident capture spans a full QNX system with 0 system false alarms."""
    mod = _load_system_noise()
    rows = [
        mod.summarize_capture(p)
        for p in sorted((ROOT / "samples").glob("incident_*"))
        if p.is_dir() and not p.name.startswith("incident_system")
    ]
    assert len(rows) >= _MIN_CAPTURES
    for row in rows:
        assert row.processes >= _MIN_PROCESSES
        assert row.threads >= _MIN_THREADS
        assert "procnto-smp-instr" in row.system_procs
        assert "slogger2" in row.system_procs
        assert row.system_false_alarms == 0
