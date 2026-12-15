"""Rich terminal report renderer for Hangwatch findings."""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from hangwatch.model import Finding, ReportOptions, Severity, Snapshot

_SEVERITY_STYLE: dict[Severity, str] = {
    "critical": "bold red",
    "high": "bold yellow",
    "medium": "bold cyan",
    "low": "dim",
}

__all__ = ["ReportOptions", "render_text_report"]


def _render_header(
    console: Console,
    snapshot: Snapshot,
    mode: str,
    findings: list[Finding],
) -> None:
    """Render target metadata header panel with release gate status."""
    release = snapshot.info.release or "unknown"
    arch = snapshot.info.cpu or "unknown"
    freemem = snapshot.info.freemem or "n/a"
    capture_path = snapshot.source.replace("\\", "/")
    source_kind = "hangwatchd (on-target) + pidin" if snapshot.has_daemon else "pidin only"
    crit = sum(1 for f in findings if f.severity == "critical")
    high = sum(1 for f in findings if f.severity == "high")
    if crit + high == 0:
        gate = "[bold green]RELEASE GATE: PASS[/bold green]"
    else:
        parts = ([f"{crit} critical"] if crit else []) + ([f"{high} high"] if high else [])
        gate = f"[bold red]RELEASE GATE: BLOCKED ({', '.join(parts)})[/bold red]"
    trace_line = (
        f"\n[bold]Kernel trace captured on target:[/bold] {snapshot.trace_path} "
        "(open in Momentics System Profiler)"
        if snapshot.trace_path
        else ""
    )
    body = (
        f"{gate}\n"
        f"[bold]Capture:[/bold] {capture_path} | [bold]Source:[/bold] {source_kind}\n"
        f"[bold]Target:[/bold] QNX {release} ({arch}) | "
        f"[bold]CPUs:[/bold] {snapshot.ncpus} | [bold]FreeMem:[/bold] {freemem}\n"
        f"[bold]Captured:[/bold] {snapshot.capture_time or 'unknown'} | "
        f"[bold]Threads:[/bold] {len(snapshot.threads)} | "
        f"[bold]Slog2:[/bold] {len(snapshot.logs)} | [bold]Mode:[/bold] {mode}{trace_line}"
    )
    console.print(Panel(body, title="Hangwatch Report", border_style="blue"))


def _render_summary_table(console: Console, findings: list[Finding]) -> None:
    """Render a compact summary table of visible findings."""
    table = Table(title=f"Findings ({len(findings)})", show_lines=False, expand=True)
    table.add_column("Severity", width=9, no_wrap=True)
    table.add_column("Rule", width=14, no_wrap=True)
    table.add_column("Title", ratio=1, min_width=32)
    table.add_column("PIDs", width=14, no_wrap=True)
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
        persist_line = (
            f"[bold]Persistence:[/bold] {finding.persistence}\n" if finding.persistence else ""
        )
        daemon_line = f"[bold]Daemon:[/bold] {finding.daemon_note}\n" if finding.daemon_note else ""
        refs_line = (
            f"[bold]Check it yourself:[/bold] {', '.join(finding.source_refs)}\n"
            if finding.source_refs
            else ""
        )
        body = (
            f"{daemon_line}"
            f"{persist_line}"
            f"{refs_line}"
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
    options: ReportOptions | None = None,
    console: Console | None = None,
) -> None:
    """Render a full diagnostic report to the terminal using Rich."""
    opts = options or ReportOptions()
    out = console or Console()
    _render_header(out, snapshot, opts.mode, findings)
    visible = findings if opts.show_all else [f for f in findings if f.severity != "low"]
    hidden_low = 0 if opts.show_all else sum(1 for f in findings if f.severity == "low")
    if not visible:
        out.print("[bold green]No diagnostic issues detected.[/bold green]")
    else:
        _render_summary_table(out, visible)
        _render_finding_details(out, visible)
    if hidden_low > 0:
        out.print(f"[dim]{hidden_low} low-severity log notes (use --all)[/dim]")
    if opts.ai_explanation:
        out.print(Panel(opts.ai_explanation, title="Incident Analysis", border_style="magenta"))
