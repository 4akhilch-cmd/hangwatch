"""Tests for ``scripts/claims_check.py`` public doc truth & forbidden-phrase auditing."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _load_claims() -> Any:
    script = ROOT / "scripts" / "claims_check.py"
    spec = importlib.util.spec_from_file_location("claims_check", script)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["claims_check"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_claims_check_catches_forbidden_and_passes_real_docs(tmp_path: Path) -> None:
    """``claims_check`` catches forbidden/stale claims and passes on current public docs."""
    mod = _load_claims()
    bad = tmp_path / "bad.md"
    bad.write_text(
        "pidin shows no owner; 45/45 matrix pass; uses DCMD_PROC_MAPINFO; 84 pytest tests.\n",
        encoding="utf-8",
    )
    errs = mod.audit_public_docs((bad,))
    joined = "\n".join(errs)
    assert "no owner" in joined
    assert "45/45" in joined
    assert "dcmd_proc_mapinfo" in joined
    assert "stale test count" in joined

    real_errs = mod.audit_public_docs()
    assert real_errs == [], "Public doc claim errors:\n" + "\n".join(real_errs)
