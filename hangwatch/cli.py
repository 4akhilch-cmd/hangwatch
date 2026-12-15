"""Typer CLI entry point for ``hangwatch``."""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated

import typer

from hangwatch import __version__
from hangwatch.cli_extra import register_extra_commands
from hangwatch.collect import SshTarget, collect_ssh, load_snapshot
from hangwatch.explain import explain_findings
from hangwatch.mcp import serve_stdio
from hangwatch.model import Finding, RuleConfig, Severity, Snapshot
from hangwatch.report import ReportOptions, render_html_report, render_text_report
from hangwatch.rules import run_all
from hangwatch.sarif import render_markdown_summary, render_sarif
from hangwatch.verify import (
    exceeds_fail_threshold,
    render_verify_html,
    render_verify_text,
    verify_folders,
)
from hangwatch.watch import WatchConfig, watch_target

app = typer.Typer(
    help="Hangwatch: QNX Neutrino 8.0 live hang and starvation analyzer (names the mutex via ELF)."
)
register_extra_commands(app)

_CRITICAL_EXIT_CODE = 2
_EXTRA_CONTEXT = {"allow_extra_args": True, "ignore_unknown_options": True}
_EXTRA_VALUE_OPTS = frozenset({"--user", "--key", "--json", "--format"})


@dataclass(frozen=True)
class _AnalyzeExtras:
    """Extra options and optional folder path parsed from ``ctx.args``."""

    folder: Path | None = None
    user: str = "root"
    key: Path | None = None
    json_out: Path | None = None
    fmt: str = "text"
    include_all: bool = False


def _version_callback(value: bool) -> None:
    """Print package version and exit when ``--version`` is passed."""
    if value:
        typer.echo(f"hangwatch {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version_callback, is_eager=True, help="Version.")
    ] = False,
) -> None:
    """Hangwatch CLI root command."""
    _ = version


def _parse_extra_options(args: list[str]) -> _AnalyzeExtras:
    """Parse optional folder argument and ``--user``, ``--key``, ``--json``, ``--all`` flags."""
    values: dict[str, str] = {}
    folder: Path | None = None
    include_all = False
    idx = 0
    while idx < len(args):
        token = args[idx]
        if token == "--all":
            include_all = True
            idx += 1
        elif "=" in token and token.startswith("--"):
            opt, val = token.split("=", 1)
            values[opt] = val
            idx += 1
        elif token in _EXTRA_VALUE_OPTS and idx + 1 < len(args):
            values[token] = args[idx + 1]
            idx += 2
        elif not token.startswith("-") and folder is None:
            folder = Path(token)
            idx += 1
        else:
            typer.echo(f"Error: unrecognized argument: {token}", err=True)
            raise typer.Exit(code=2)
    return _AnalyzeExtras(
        folder=folder,
        user=values.get("--user", "root"),
        key=Path(values["--key"]) if "--key" in values else None,
        json_out=Path(values["--json"]) if "--json" in values else None,
        fmt=values.get("--format", "text").strip().lower(),
        include_all=include_all,
    )


def _acquire_snapshot(host: str | None, extras: _AnalyzeExtras) -> Snapshot:
    """Load a snapshot from a local folder or collect one live over SSH."""
    if host:
        target = SshTarget(host=host, user=extras.user, key=extras.key)
        with tempfile.TemporaryDirectory(prefix="hangwatch_") as tmp_dir:
            return collect_ssh(target, Path(tmp_dir))
    if extras.folder is None or not extras.folder.is_dir():
        typer.echo(f"Error: folder not found: {extras.folder}", err=True)
        raise typer.Exit(code=1)
    return load_snapshot(extras.folder)


def _emit_analyze_outputs(
    snapshot: Snapshot,
    findings: list[Finding],
    html: Path | None,
    extras: _AnalyzeExtras,
    offline: bool,
) -> None:
    """Render terminal, optional HTML, and optional JSON outputs for ``analyze``."""
    mode, ai_text = explain_findings(snapshot, findings, offline=offline)
    if extras.fmt == "markdown":
        typer.echo(render_markdown_summary(snapshot, findings))
    else:
        ai_out = ai_text if mode == "online" else None
        render_text_report(snapshot, findings, ReportOptions(mode, ai_out, extras.include_all))
    if html is not None:
        html.parent.mkdir(parents=True, exist_ok=True)
        html_opts = ReportOptions(mode=mode, ai_explanation=ai_text, show_all=extras.include_all)
        html.write_text(render_html_report(snapshot, findings, options=html_opts), encoding="utf-8")
    if extras.json_out is not None:
        extras.json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "source": snapshot.source,
            "release": snapshot.info.release,
            "ncpus": snapshot.ncpus,
            "findings": [asdict(f) for f in findings],
        }
        extras.json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")


@app.command(context_settings=_EXTRA_CONTEXT)
def analyze(
    ctx: typer.Context,
    host: Annotated[str | None, typer.Option("--host", help="Collect live over SSH.")] = None,
    binary: Annotated[list[Path] | None, typer.Option("--binary", help="ELF binary.")] = None,
    html: Annotated[Path | None, typer.Option("--html", help="HTML report path.")] = None,
    offline: Annotated[bool, typer.Option("--offline", help="Skip LLM calls.")] = False,
) -> None:
    """Analyze a QNX snapshot folder (or live --host); names the mutex via ELF symbols.

    Also accepts: [FOLDER] [--user USER] [--key KEY] [--json PATH] [--all].

    Examples:
      hangwatch analyze samples/incident_bugs --html reports/bugs.html --offline
      hangwatch analyze samples/incident_bugs --binary samples/incident_bugs/bin/mutex_demo
      hangwatch analyze --host 192.168.122.50 --json out.json --offline
    """
    extras = _parse_extra_options(list(ctx.args))
    snapshot = _acquire_snapshot(host, extras)
    findings = run_all(snapshot, RuleConfig(binaries=binary or [], include_all=extras.include_all))
    _emit_analyze_outputs(snapshot, findings, html, extras, offline)
    if any(finding.severity == "critical" for finding in findings):
        raise typer.Exit(code=_CRITICAL_EXIT_CODE)


@app.command()
def collect(
    host: Annotated[str, typer.Option("--host", help="Target QNX IP or hostname.")],
    out: Annotated[Path, typer.Option("--out", help="Output directory for captured files.")],
    user: Annotated[str, typer.Option("--user", help="SSH username.")] = "root",
    key: Annotated[Path | None, typer.Option("--key", help="SSH private key path.")] = None,
) -> None:
    """Collect live QNX diagnostics over SSH into a local directory."""
    snap = collect_ssh(SshTarget(host=host, user=user, key=key), out)
    typer.echo(f"Collected {len(snap.threads)} threads, {len(snap.logs)} logs into {out}")


@app.command()
def watch(
    host: Annotated[str, typer.Option("--host", help="Target QNX IP or hostname.")],
    interval: Annotated[float, typer.Option("--interval", help="Poll interval (s).")] = 2.0,
    out: Annotated[Path, typer.Option("--out", help="Bundle output directory.")] = Path(
        "incidents"
    ),
    once: Annotated[bool, typer.Option("--once", help="Run one poll and exit.")] = False,
    user: Annotated[str, typer.Option("--user", help="SSH username.")] = "root",
) -> None:
    """Watch a live QNX target and freeze an incident bundle on persistent hangs."""
    watch_target(
        WatchConfig(
            target=SshTarget(host=host, user=user), interval=interval, out_dir=out, once=once
        )
    )


@app.command()
def verify(
    before_dir: Annotated[Path, typer.Argument(help="Capture folder before the fix.")],
    after_dir: Annotated[Path, typer.Argument(help="Capture folder after the fix.")],
    html: Annotated[Path | None, typer.Option("--html", help="Verify HTML report path.")] = None,
) -> None:
    """Compare BEFORE and AFTER captures; exit 0 only if all critical/high issues are fixed."""
    result = verify_folders(before_dir, after_dir)
    render_verify_text(result)
    if html is not None:
        html.parent.mkdir(parents=True, exist_ok=True)
        html.write_text(render_verify_html(result), encoding="utf-8")
    if not result.passed:
        raise typer.Exit(code=_CRITICAL_EXIT_CODE)


@app.command()
def check(
    folder: Annotated[Path, typer.Argument(help="Capture folder to gate in CI.")],
    fail_on: Annotated[str, typer.Option("--fail-on", help="critical, high, or medium.")] = "high",
    sarif: Annotated[Path | None, typer.Option("--sarif", help="Write SARIF 2.1.0 report.")] = None,
    markdown: Annotated[
        Path | None, typer.Option("--markdown", help="Write PR/step-summary Markdown report.")
    ] = None,
) -> None:
    """CI gate: exit 2 if any finding is at or above ``--fail-on`` severity."""
    level = fail_on.strip().lower()
    if level not in {"critical", "high", "medium"}:
        typer.echo("Error: --fail-on must be one of critical, high, medium.", err=True)
        raise typer.Exit(code=1)
    sev: Severity = "critical" if level == "critical" else ("high" if level == "high" else "medium")
    snapshot = load_snapshot(folder)
    findings = run_all(snapshot, RuleConfig())
    render_text_report(snapshot, findings, options=ReportOptions(mode="offline"))
    if sarif is not None:
        sarif.parent.mkdir(parents=True, exist_ok=True)
        sarif.write_text(json.dumps(render_sarif(snapshot, findings), indent=2), encoding="utf-8")
    if markdown is not None:
        markdown.parent.mkdir(parents=True, exist_ok=True)
        markdown.write_text(
            render_markdown_summary(snapshot, findings, fail_on=sev), encoding="utf-8"
        )
    if exceeds_fail_threshold(findings, sev):
        raise typer.Exit(code=_CRITICAL_EXIT_CODE)


@app.command()
def mcp() -> None:
    """Start the Hangwatch stdio JSON-RPC 2.0 MCP server."""
    serve_stdio()
