"""Additional Hangwatch CLI commands registered onto the root Typer app."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from hangwatch.collect import SshTarget
from hangwatch.dashboard import DashboardConfig, RecordConfig, record_session, serve_dashboard
from hangwatch.doctor import render_doctor_report, run_doctor
from hangwatch.lint import LintOptions, run_lint_cli

_EXTRA_CTX = {"allow_extra_args": True, "ignore_unknown_options": True}
_LINT_VALUE_OPTS = frozenset({"--sarif", "--json", "--capture", "--fixed"})


def _parse_lint_args(args: list[str]) -> tuple[list[Path], dict[str, str]]:
    """Parse positional paths and ``--sarif/--json/--capture/--fixed`` options."""
    paths: list[Path] = []
    values: dict[str, str] = {}
    idx = 0
    while idx < len(args):
        tok = args[idx]
        if "=" in tok and tok.startswith("--"):
            opt, val = tok.split("=", 1)
            values[opt] = val
            idx += 1
        elif tok in _LINT_VALUE_OPTS and idx + 1 < len(args):
            values[tok] = args[idx + 1]
            idx += 2
        elif not tok.startswith("-"):
            paths.append(Path(tok))
            idx += 1
        else:
            idx += 1
    return paths, values


def lint_cmd(
    ctx: typer.Context,
    define: Annotated[
        list[str] | None, typer.Option("--define", "-D", help="Preprocessor macro to define.")
    ] = None,
) -> None:
    """Predict QNX 8.0 deadlocks, orphaned mutexes, and priority inversions in C code.

    Usage: hangwatch lint PATH... [--define NAME] [--sarif PATH] [--json PATH]
                          [--capture DIR] [--fixed DIR]
    """
    paths, vals = _parse_lint_args(list(ctx.args))
    if not paths:
        typer.echo("Error: provide at least one C file or directory to lint.", err=True)
        raise typer.Exit(code=1)
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        typer.echo(f"Error: no such file or directory: {', '.join(missing)}", err=True)
        raise typer.Exit(code=1)
    opts = LintOptions(
        paths=paths,
        defines=define or [],
        sarif_out=Path(vals["--sarif"]) if "--sarif" in vals else None,
        json_out=Path(vals["--json"]) if "--json" in vals else None,
        capture=Path(vals["--capture"]) if "--capture" in vals else None,
        fixed=Path(vals["--fixed"]) if "--fixed" in vals else None,
    )
    code = run_lint_cli(opts)
    if code != 0:
        raise typer.Exit(code=code)


def dashboard_cmd(
    host: Annotated[str, typer.Option("--host", help="Target QNX IP for live SSE mode.")] = "",
    replay: Annotated[Path | None, typer.Option("--replay", help="Replay session/capture.")] = None,
    binaries: Annotated[
        Path | None, typer.Option("--binaries", help="Directory with target ELF binaries.")
    ] = Path("samples/incident_bugs/bin"),
    port: Annotated[int, typer.Option("--port", help="Local HTTP port.")] = 8765,
    user: Annotated[str, typer.Option("--user", help="SSH username.")] = "root",
) -> None:
    """Launch the Hangwatch live SSE dashboard (``--host`` or ``--replay``)."""
    if not host and replay is None:
        typer.echo("Error: pass either --host IP or --replay DIR.", err=True)
        raise typer.Exit(code=1)
    bin_dir = binaries if binaries is not None and binaries.is_dir() else None
    serve_dashboard(
        DashboardConfig(host=host, port=port, user=user, replay_dir=replay, binaries_dir=bin_dir)
    )


def record_cmd(
    host: Annotated[str, typer.Option("--host", help="Target QNX IP address.")],
    seconds: Annotated[int, typer.Option("--seconds", help="Duration in seconds.")] = 60,
    out: Annotated[Path, typer.Option("--out", help="Output session directory.")] = Path(
        "samples/live_session"
    ),
    user: Annotated[str, typer.Option("--user", help="SSH username.")] = "root",
) -> None:
    """Record a live QNX session into ``DIR/frames/NNNN.json`` + ``session.json``."""
    dest = record_session(
        RecordConfig(target=SshTarget(host=host, user=user), seconds=seconds, out_dir=out)
    )
    typer.echo(f"Recorded {seconds}s session into {dest}")


def doctor_cmd(
    host: Annotated[str, typer.Option("--host", help="Target QNX IP or hostname.")],
    user: Annotated[str, typer.Option("--user", help="SSH username.")] = "root",
) -> None:
    """Run a one-shot QNX 8.0 target readiness checklist over SSH."""
    report = run_doctor(SshTarget(host=host, user=user))
    render_doctor_report(report)
    if not report.ok:
        raise typer.Exit(code=1)


def register_extra_commands(app: typer.Typer) -> None:
    """Attach additional subcommands to ``app`` without inflating ``cli.py``."""
    app.command("lint", context_settings=_EXTRA_CTX)(lint_cmd)
    app.command("dashboard")(dashboard_cmd)
    app.command("record")(record_cmd)
    app.command("doctor")(doctor_cmd)
