"""Terminal and self-contained HTML report renderers."""

from hangwatch.report.html import build_verdict, render_html_report
from hangwatch.report.text import ReportOptions, render_text_report

__all__ = ["ReportOptions", "build_verdict", "render_html_report", "render_text_report"]
