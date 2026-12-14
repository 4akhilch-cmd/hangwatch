"""Rich terminal report renderer for QNX Lens findings."""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from qnx_lens.model import Finding, Severity, Snapshot

_SEVERITY_STYLE: dict[Severity, str] = {
    "critical": "bold red",
    "high": "bold yellow",
    "medium": "bold cyan",
    "low": "dim",
}


def _render_header(console: Console, snapshot: Snapshot, mode: str) -> None:
    """Render target metadata header panel."""
    release = snapshot.info.release or "unknown"
    arch = snapshot.info.cpu or "unknown"
    freemem = snapshot.info.freemem or "n/a"
    body = (
        f"[bold]Source:[/bold] {snapshot.source}\n"
        f"[bold]Target:[/bold] QNX {release} ({arch}) | "
        f"[bold]CPUs:[/bold] {snapshot.ncpus} | [bold]FreeMem:[/bold] {freemem}\n"
        f"[bold]Captured:[/bold] {snapshot.capture_time or 'n/a'} | "
        f"[bold]Threads:[/bold] {len(snapshot.threads)} | "
        f"[bold]Slog2:[/bold] {len(snapshot.logs)} | [bold]Mode:[/bold] {mode}"
    )
    console.print(Panel(body, title="QNX Lens Diagnostic Report", border_style="blue"))


def _render_summary_table(console: Console, findings: list[Finding]) -> None:
    """Render a compact summary table of all findings."""
    table = Table(title=f"Findings ({len(findings)})", show_lines=False)
    table.add_column("Severity", width=10)
    table.add_column("Rule", width=22)
    table.add_column("Title")
    table.add_column("PIDs", width=16)
    for finding in findings:
        style = _SEVERITY_STYLE[finding.severity]
        pids_text = ", ".join(str(pid) for pid in finding.pids) or "-"
        table.add_row(
            f"[{style}]{finding.severity.upper()}[/{style}]",
            finding.rule_id,
            finding.title,
            pids_text,
        )
    console.print(table)


def _render_finding_details(console: Console, findings: list[Finding]) -> None:
    """Render detailed evidence, explanation, and fix for critical/high/medium findings."""
    detailed = [f for f in findings if f.severity in {"critical", "high", "medium"}]
    for finding in detailed:
        style = _SEVERITY_STYLE[finding.severity]
        evidence_lines = "\n".join(f"  {line}" for line in finding.evidence[:4])
        body = (
            f"[bold]Explanation:[/bold] {finding.explanation}\n"
            f"[bold]Evidence:[/bold]\n{evidence_lines}\n"
            f"[bold]Fix:[/bold] {finding.fix}"
        )
        console.print(
            Panel(
                body,
                title=f"[{style}][{finding.severity.upper()}][/{style}] {finding.title}",
                border_style=style.split()[-1],
            )
        )


def render_text_report(
    snapshot: Snapshot,
    findings: list[Finding],
    mode: str = "offline",
    ai_explanation: str | None = None,
    console: Console | None = None,
) -> None:
    """Render a full diagnostic report to the terminal using Rich."""
    out = console or Console()
    _render_header(out, snapshot, mode)
    if not findings:
        out.print("[bold green]No diagnostic issues detected.[/bold green]")
    else:
        _render_summary_table(out, findings)
        _render_finding_details(out, findings)
    if ai_explanation:
        out.print(Panel(ai_explanation, title="AI Explanation", border_style="magenta"))
