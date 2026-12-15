"""Tests for the generated GitHub Pages landing datasheet (``docs/index.html``)."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
ALLOWED_EXTERNAL_PREFIXES = (
    "https://github.com/4akhilch-cmd/",
    "https://github.com/qnx/codelabs",
)
_ATTR_RE = re.compile(r'(?:href|src)="([^"]+)"')


def _load_builder() -> Any:
    script = ROOT / "scripts" / "build_landing.py"
    spec = importlib.util.spec_from_file_location("build_landing", script)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["build_landing"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_landing_page_links_and_matrix_numbers() -> None:
    """``docs/index.html`` has only allowed external URLs, valid local links, and matrix counts."""
    mod = _load_builder()
    stats = mod.parse_matrix_stats()
    html: str = mod.build_landing_html()
    assert f"{stats.passed}/{stats.total}" in html
    assert stats.ipc_detect in html

    for target in _ATTR_RE.findall(html):
        if target.startswith(("http://", "https://")):
            assert target.startswith(ALLOWED_EXTERNAL_PREFIXES), f"Disallowed URL: {target}"
        elif not target.startswith(("#", "data:")):
            clean = target.split("?", 1)[0].split("#", 1)[0]
            assert (DOCS / clean).exists(), f"Missing local target: {clean}"
