"""Typer CLI entry point for ``qnx-lens``."""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated

import typer

from qnx_lens.collect import SshTarget, collect_ssh, load_snapshot
from qnx_lens.explain import explain_findings
from qnx_lens.model import Finding, RuleConfig, Snapshot
from qnx_lens.report import render_html_report, render_text_report
from qnx_lens.rules import run_all

app = typer.Typer(help="QNX Neutrino 8.0 diagnostic analyzer.")

_CRITICAL_EXIT_CODE = 2
_EXTRA_CONTEXT = {"allow_extra_args": True, "ignore_unknown_options": True}
_EXTRA_VALUE_OPTS = frozenset({"--user", "--key", "--json"})


@dataclass(frozen=True)
class _AnalyzeExtras:
    """Extra options and optional folder path parsed from ``ctx.args``."""

    folder: Path | None = None
    user: str = "root"
    key: Path | None = None
    json_out: Path | None = None


@app.callback()
def main() -> None:
    """QNX Lens CLI root command."""


def _parse_extra_options(args: list[str]) -> _AnalyzeExtras:
    """Parse optional folder argument and ``--user``, ``--key``, ``--json`` flags."""
    values: dict[str, str] = {}
    folder: Path | None = None
    idx = 0
    while idx < len(args):
        token = args[idx]
        if "=" in token and token.startswith("--"):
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
    )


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


def _acquire_snapshot(host: str | None, extras: _AnalyzeExtras) -> Snapshot:
    """Load a snapshot from a local folder or collect one live over SSH."""
    if host:
        target = SshTarget(host=host, user=extras.user, key=extras.key)
        with tempfile.TemporaryDirectory(prefix="qnx_lens_") as tmp_dir:
            return collect_ssh(target, Path(tmp_dir))
    if extras.folder is None or not extras.folder.is_dir():
        typer.echo(f"Error: folder not found: {extras.folder}", err=True)
        raise typer.Exit(code=1)
    return load_snapshot(extras.folder)


@app.command(context_settings=_EXTRA_CONTEXT)
def analyze(
    ctx: typer.Context,
    host: Annotated[
        str | None,
        typer.Option("--host", help="Collect and analyze live diagnostics over SSH."),
    ] = None,
    binary: Annotated[
        list[Path] | None,
        typer.Option("--binary", help="ELF binary to check against buildfiles."),
    ] = None,
    html: Annotated[
        Path | None,
        typer.Option("--html", help="Write self-contained HTML report to this path."),
    ] = None,
    offline: Annotated[
        bool,
        typer.Option("--offline", help="Skip LLM calls and use deterministic explanations."),
    ] = False,
) -> None:
    """Analyze a QNX diagnostic snapshot folder (or live --host) and report findings.

    Usage: qnx-lens analyze [FOLDER] [--host HOST] [--user USER] [--key KEY]
           [--binary PATH]... [--html PATH] [--json PATH] [--offline]
    """
    extras = _parse_extra_options(list(ctx.args))
    snapshot = _acquire_snapshot(host, extras)
    config = RuleConfig(binaries=binary or [])
    findings = run_all(snapshot, config)
    mode, ai_text = explain_findings(snapshot, findings, offline=offline)
    shown_ai = ai_text if mode == "online" else None
    render_text_report(snapshot, findings, mode=mode, ai_explanation=shown_ai)
    if html is not None:
        _write_html(html, snapshot, findings, mode=mode, ai_text=ai_text)
    if extras.json_out is not None:
        _write_json(extras.json_out, snapshot, findings)
    if any(finding.severity == "critical" for finding in findings):
        raise typer.Exit(code=_CRITICAL_EXIT_CODE)


@app.command()
def collect(
    host: Annotated[str, typer.Option("--host", help="Target QNX IP address or hostname.")],
    out: Annotated[Path, typer.Option("--out", help="Output directory for captured files.")],
    user: Annotated[str, typer.Option("--user", help="SSH username.")] = "root",
    key: Annotated[Path | None, typer.Option("--key", help="SSH private key path.")] = None,
) -> None:
    """Collect live QNX diagnostics over SSH into a local directory."""
    snapshot = collect_ssh(SshTarget(host=host, user=user, key=key), out)
    typer.echo(
        f"Collected {len(snapshot.threads)} threads and {len(snapshot.logs)} slog2 events "
        f"from {snapshot.source} into {out}"
    )
