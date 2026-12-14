"""Typer CLI entry point for ``qnx-lens``."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from qnx_lens.collect import load_snapshot
from qnx_lens.explain import explain_findings
from qnx_lens.model import Finding, RuleConfig, Snapshot
from qnx_lens.report import render_html_report, render_text_report
from qnx_lens.rules import run_all

app = typer.Typer(help="QNX Neutrino 8.0 diagnostic analyzer.")


@app.callback()
def main() -> None:
    """QNX Lens CLI root command."""


_CRITICAL_EXIT_CODE = 2


def _write_json(path: Path, snapshot: Snapshot, findings: list[Finding]) -> None:
    """Serialize findings and target metadata to a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": snapshot.source,
        "release": snapshot.info.release,
        "ncpus": snapshot.ncpus,
        "findings": [asdict(finding) for finding in findings],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_html(
    path: Path,
    snapshot: Snapshot,
    findings: list[Finding],
    mode: str,
    ai_text: str | None,
) -> None:
    """Render and write the offline single-file HTML report."""
    path.parent.mkdir(parents=True, exist_ok=True)
    html = render_html_report(snapshot, findings, mode=mode, ai_explanation=ai_text)
    path.write_text(html, encoding="utf-8")


@app.command()
def analyze(
    folder: Annotated[Path, typer.Argument(help="Path to captured QNX diagnostics folder.")],
    binary: Annotated[
        list[Path] | None,
        typer.Option("--binary", help="ELF binary to check against buildfiles."),
    ] = None,
    html: Annotated[
        Path | None,
        typer.Option("--html", help="Write self-contained HTML report to this path."),
    ] = None,
    json_out: Annotated[
        Path | None,
        typer.Option("--json", help="Write JSON findings report to this path."),
    ] = None,
    offline: Annotated[
        bool,
        typer.Option("--offline", help="Skip LLM calls and use deterministic explanations."),
    ] = False,
) -> None:
    """Analyze a QNX diagnostic snapshot and report findings."""
    if not folder.is_dir():
        typer.echo(f"Error: folder not found: {folder}", err=True)
        raise typer.Exit(code=1)
    snapshot = load_snapshot(folder)
    config = RuleConfig(binaries=binary or [])
    findings = run_all(snapshot, config)
    mode, ai_text = explain_findings(snapshot, findings, offline=offline)
    shown_ai = ai_text if mode == "online" else None
    render_text_report(snapshot, findings, mode=mode, ai_explanation=shown_ai)
    if html is not None:
        _write_html(html, snapshot, findings, mode=mode, ai_text=ai_text)
    if json_out is not None:
        _write_json(json_out, snapshot, findings)
    if any(finding.severity == "critical" for finding in findings):
        raise typer.Exit(code=_CRITICAL_EXIT_CODE)
