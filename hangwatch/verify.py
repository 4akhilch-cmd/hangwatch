"""Before/after fix verification and CI severity gate helpers."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from hangwatch.collect import load_snapshot
from hangwatch.model import SEVERITY_ORDER, Finding, RuleConfig, Severity, Snapshot
from hangwatch.report.assets import FAVICON_DATA_URI, REPORT_CSS, REPORT_TAGLINE, THEME_JS
from hangwatch.rules import run_all

if TYPE_CHECKING:
    from rich.console import Console

DiffStatus = Literal["fixed", "still_present", "new"]


@dataclass(frozen=True)
class VerifyRow:
    """Single finding diff entry comparing before and after snapshots."""

    status: DiffStatus
    rule_id: str
    severity: Severity
    process: str
    thread: str
    title: str


@dataclass(frozen=True)
class VerifyResult:
    """Result of comparing a BEFORE snapshot against an AFTER snapshot."""

    before_source: str
    after_source: str
    rows: list[VerifyRow]
    passed: bool


def _finding_identity(snapshot: Snapshot, finding: Finding) -> tuple[str, str, str]:
    """Build a stable ``(rule_id, process_basename, thread_name)`` key for diffing."""
    procs = sorted({snapshot.process_basename_for_pid(pid) for pid in finding.pids})
    proc_label = ", ".join(procs) if procs else "-"
    thread_label = "-"
    if finding.pids:
        for thread in snapshot.threads:
            if (
                thread.pid in finding.pids
                and thread.thread_name
                and thread.thread_name in finding.title
            ):
                thread_label = thread.thread_name
                break
    return (finding.rule_id, proc_label, thread_label)


def _index_findings(
    snapshot: Snapshot,
    findings: list[Finding],
) -> dict[tuple[str, str, str], Finding]:
    """Map each finding to its ``(rule_id, process, thread)`` diff key."""
    return {_finding_identity(snapshot, finding): finding for finding in findings}


def verify_folders(before_dir: Path, after_dir: Path) -> VerifyResult:
    """Compare findings between ``before_dir`` and ``after_dir`` to prove a fix."""
    before_snap = load_snapshot(before_dir)
    after_snap = load_snapshot(after_dir)
    before_map = _index_findings(before_snap, run_all(before_snap, RuleConfig()))
    after_map = _index_findings(after_snap, run_all(after_snap, RuleConfig()))

    rows: list[VerifyRow] = []
    for key, finding in before_map.items():
        status: DiffStatus = "still_present" if key in after_map else "fixed"
        rows.append(VerifyRow(status, key[0], finding.severity, key[1], key[2], finding.title))
    for key, finding in after_map.items():
        if key not in before_map:
            rows.append(VerifyRow("new", key[0], finding.severity, key[1], key[2], finding.title))

    rows.sort(key=lambda r: (SEVERITY_ORDER[r.severity], r.status, r.rule_id, r.process))
    unresolved_severe = any(
        r.status in {"still_present", "new"} and r.severity in {"critical", "high"} for r in rows
    )
    return VerifyResult(
        before_source=before_dir.as_posix(),
        after_source=after_dir.as_posix(),
        rows=rows,
        passed=not unresolved_severe,
    )


def render_verify_text(result: VerifyResult, console: Console | None = None) -> None:
    """Render a Rich before/after verification table to the terminal."""
    console_mod: Any = importlib.import_module("rich.console")
    panel_mod: Any = importlib.import_module("rich.panel")
    table_mod: Any = importlib.import_module("rich.table")
    out = console or console_mod.Console()
    verdict = "PASS: all critical/high issues fixed and no new high+ regressions."
    style = "green"
    if not result.passed:
        verdict = "FAIL: unresolved or newly introduced critical/high issues remain."
        style = "red"
    out.print(
        panel_mod.Panel(
            f"[bold]Before:[/bold] {result.before_source}\n"
            f"[bold]After:[/bold]  {result.after_source}\n"
            f"[bold {style}]{verdict}[/bold {style}]",
            title="Hangwatch Verify",
            border_style=style,
        )
    )
    table = table_mod.Table(title=f"Diff ({len(result.rows)} finding(s))", expand=True)
    table.add_column("Status", width=13, no_wrap=True)
    table.add_column("Severity", width=9, no_wrap=True)
    table.add_column("Rule", width=14, no_wrap=True)
    table.add_column("Process", width=14, no_wrap=True)
    table.add_column("Title", ratio=1, min_width=28)
    for row in result.rows:
        label = row.status.replace("_", " ").upper()
        table.add_row(label, row.severity.upper(), row.rule_id, row.process, row.title)
    out.print(table)


def render_verify_html(result: VerifyResult) -> str:
    """Render a single-file offline HTML before/after verification datasheet."""
    verdict = (
        "PASS: all critical/high issues fixed with zero high+ regressions."
        if result.passed
        else "FAIL: critical/high issues remain or were introduced."
    )
    verdict_cls = "verdict" if result.passed else "verdict verdict-alert"
    stamp = (
        '<span class="hw-stamp">VERIFICATION: PASS</span>'
        if result.passed
        else '<span class="hw-stamp hw-stamp-blocked">VERIFICATION: FAIL</span>'
    )
    body_rows = "".join(
        f'<tr><td><span class="badge b-{row.status}">'
        f"{escape(row.status.replace('_', ' ').upper())}</span></td>"
        f"<td>{escape(row.severity.upper())}</td><td>{escape(row.rule_id)}</td>"
        f"<td>{escape(row.process)}</td><td>{escape(row.thread)}</td>"
        f"<td>{escape(row.title)}</td></tr>"
        for row in result.rows
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<link rel="icon" href="{FAVICON_DATA_URI}">'
        f"<title>Hangwatch Verify Report</title><style>{REPORT_CSS}</style></head><body>"
        '<div class="hw-sheet"><header class="hw-header" style="display:block">'
        '<div class="controls" style="justify-content:space-between;margin-bottom:4px">'
        f'<div class="hw-brand"><h1 class="hw-title">HANGWATCH FIX VERIFICATION</h1>{stamp}</div>'
        '<div class="hw-controls"><a href="app.html" class="hw-btn">Try your own capture</a>'
        '<button id="hw-theme-btn" class="hw-btn" type="button" '
        'onclick="toggleHwTheme()">NIGHT</button></div></div>'
        f'<p class="tagline">{REPORT_TAGLINE}</p></header><main>'
        '<div class="verify-cols">'
        f'<div class="verify-box"><strong>BEFORE:</strong> {escape(result.before_source)}</div>'
        f'<div class="verify-box"><strong>AFTER:</strong> {escape(result.after_source)}</div>'
        f'</div><div class="{verdict_cls}">{escape(verdict)}</div>'
        '<section class="hw-fig"><div class="hw-fig-head">'
        '<h2 class="hw-fig-title">BEFORE / AFTER FINDING DIFF</h2>'
        f'<span class="hw-fig-sub">{len(result.rows)} FINDING(S) COMPARED</span></div>'
        '<div class="table-wrap"><table><thead><tr><th scope="col">Status</th>'
        '<th scope="col">Severity</th><th scope="col">Rule</th><th scope="col">Process</th>'
        f'<th scope="col">Thread</th><th scope="col">Title</th></tr></thead>'
        f"<tbody>{body_rows}</tbody></table></div></section>"
        '<div class="hw-titleblock" aria-label="Drawing title block">'
        '<div class="hw-tb-cell"><span class="hw-tb-lbl">DOCUMENT</span>'
        "<strong>FIX VERIFICATION SHEET</strong></div>"
        '<div class="hw-tb-cell"><span class="hw-tb-lbl">SHEET</span>3 OF 4</div>'
        '<div class="hw-tb-cell"><span class="hw-tb-lbl">REV</span>QL9</div></div>'
        f"</main></div><script>{THEME_JS}</script></body></html>"
    )


def exceeds_fail_threshold(findings: list[Finding], fail_on: Severity) -> bool:
    """Return True if any finding has severity at or above ``fail_on``."""
    cutoff = SEVERITY_ORDER[fail_on]
    return any(SEVERITY_ORDER[finding.severity] <= cutoff for finding in findings)
