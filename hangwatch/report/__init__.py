"""Terminal and self-contained HTML report renderers."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

from hangwatch.model import Finding, ReportOptions, Snapshot
from hangwatch.report.html import build_verdict, render_html_report

if TYPE_CHECKING:
    from rich.console import Console


def render_text_report(
    snapshot: Snapshot,
    findings: list[Finding],
    options: ReportOptions | None = None,
    console: Console | None = None,
) -> None:
    """Render a terminal report using Rich (lazily imported for browser compatibility)."""
    text_mod: Any = importlib.import_module("hangwatch.report.text")
    text_mod.render_text_report(snapshot, findings, options=options, console=console)


__all__ = ["ReportOptions", "build_verdict", "render_html_report", "render_text_report"]
