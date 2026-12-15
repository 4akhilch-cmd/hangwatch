"""Smoke test for ``scripts/mcp_demo.py`` end-to-end stdio MCP agent loop."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _load_mcp_demo() -> Any:
    """Import ``scripts/mcp_demo.py`` by file path."""
    spec = importlib.util.spec_from_file_location("mcp_demo", ROOT / "scripts" / "mcp_demo.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mcp_demo"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_mcp_demo_runs_analyze_lint_patch_verify_loop() -> None:
    """``scripts/mcp_demo.py`` completes the real JSON-RPC stdio loop and prints PASS."""
    mod = _load_mcp_demo()
    transcript = mod.run_demo()
    assert "initialize -> hangwatch" in transcript
    assert "analyze(samples/incident_bugs)" in transcript
    assert "stats_lock" in transcript and "cfg_lock" in transcript
    assert "HW-L001 at line 67" in transcript
    assert "verify(incident_bugs -> incident_fixed) -> PASS" in transcript
