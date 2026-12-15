"""WCAG AA (>= 4.5:1) contrast and no-orange token tests for ``hangwatch/report/theme.css``."""

from __future__ import annotations

import re
from pathlib import Path

THEME_CSS = Path(__file__).resolve().parent.parent / "hangwatch" / "report" / "theme.css"
_VAR_RE = re.compile(r"--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;")
_MIN_AA_CONTRAST = 4.5
_SRGB_LINEAR_CUTOFF = 0.03928


def _parse_block(css: str, start_marker: str) -> dict[str, str]:
    idx = css.index(start_marker)
    brace_open = css.index("{", idx)
    brace_close = css.index("}", brace_open)
    block = css[brace_open:brace_close]
    return {m.group(1): m.group(2) for m in _VAR_RE.finditer(block)}


def _rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= _SRGB_LINEAR_CUTOFF else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _rel_luminance(fg), _rel_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def test_theme_no_orange_and_wcag_aa_contrast() -> None:
    """Light and dark tokens contain zero QL9 orange and pass >= 4.5:1 AA contrast."""
    css = THEME_CSS.read_text(encoding="utf-8")
    assert "#E8590C" not in css.upper()
    assert "#F4F1EA" not in css.upper()

    light = _parse_block(css, ":root {")
    dark = _parse_block(css, '[data-theme="dark"]')

    for mode, tokens in (("light", light), ("dark", dark)):
        for bg_key in ("bg", "surface"):
            for fg_key in ("text", "muted", "accent", "crit", "ok"):
                ratio = _contrast(tokens[fg_key], tokens[bg_key])
                assert ratio >= _MIN_AA_CONTRAST, (
                    f"{mode} {fg_key}({tokens[fg_key]}) on {bg_key}({tokens[bg_key]}) "
                    f"= {ratio:.2f} < {_MIN_AA_CONTRAST}"
                )
    # Amber chip contrast in light mode
    amber_ratio = _contrast(light["warn"], light["warn-bg"])
    assert amber_ratio >= _MIN_AA_CONTRAST, f"light warn chip = {amber_ratio:.2f}"
