"""Self-contained, offline, accessible dark-theme HTML report renderer."""

from __future__ import annotations

import re
from html import escape

from hangwatch.model import Finding, LogEvent, ReportOptions, Snapshot
from hangwatch.report.assets import REPORT_CSS, REPORT_JS
from hangwatch.report.stepper import render_stepper, thread_rows_html
from hangwatch.report.svg import render_wait_for_svg

_HIGHLIGHT_LOG_RE = re.compile(r"deadline|miss|error|fail|fatal|segv|abort", re.IGNORECASE)
_MAX_TIMELINE_EVENTS = 60


def _deadlock_phrase(ipc_count: int, mutex_count: int) -> str:
    """Format the deadlock portion of the verdict from IPC and mutex finding counts."""
    total = ipc_count + mutex_count
    breakdown: list[str] = []
    if ipc_count:
        breakdown.append(f"{ipc_count} IPC")
    if mutex_count:
        breakdown.append(f"{mutex_count} mutex")
    noun = "deadlock" if total == 1 else "deadlocks"
    return f"{total} {noun} ({', '.join(breakdown)})"


_TWO_PARTS = 2


def _join_clauses(parts: list[str]) -> str:
    """Join verdict clauses into an English sentence."""
    if not parts:
        return "No hangs, deadlocks, or thread starvation detected."
    if len(parts) == 1:
        return f"{parts[0]}."
    if len(parts) == _TWO_PARTS:
        return f"{parts[0]} and {parts[1]}."
    return f"{', '.join(parts[:-1])}, and {parts[-1]}."


def build_verdict(findings: list[Finding]) -> str:
    """Compose an exact one-sentence verdict from finding counts by rule."""
    ipc_count = sum(1 for f in findings if f.rule_id == "deadlock")
    mutex_count = sum(1 for f in findings if f.rule_id == "mutex_deadlock")
    inv_count = sum(1 for f in findings if f.rule_id == "priority_inversion")
    starved = sum(1 for f in findings if f.rule_id == "starvation")
    saturated = sum(1 for f in findings if f.rule_id == "server_saturation")
    missing_libs = sum(1 for f in findings if f.rule_id == "buildfile_missing_lib")
    parts: list[str] = []
    if ipc_count + mutex_count > 0:
        parts.append(_deadlock_phrase(ipc_count, mutex_count))
    if inv_count:
        noun = "priority inversion" if inv_count == 1 else "priority inversions"
        parts.append(f"{inv_count} {noun}")
    if starved:
        noun = "starved control thread" if starved == 1 else "starved control threads"
        parts.append(f"{starved} {noun}")
    if saturated:
        noun = "saturated server" if saturated == 1 else "saturated servers"
        parts.append(f"{saturated} {noun}")
    if missing_libs:
        noun = "missing shared library" if missing_libs == 1 else "missing shared libraries"
        parts.append(f"{missing_libs} {noun}")
    return _join_clauses(parts)


def _render_kpis(snapshot: Snapshot, findings: list[Finding]) -> str:
    """Render severity count and snapshot metric KPI cards."""
    counts = {
        lvl: sum(1 for f in findings if f.severity == lvl)
        for lvl in ("critical", "high", "medium", "low")
    }
    items = [
        ("Critical", str(counts["critical"])),
        ("High", str(counts["high"])),
        ("Medium", str(counts["medium"])),
        ("Low", str(counts["low"])),
        ("Threads", str(len(snapshot.threads))),
        ("Slog2 Events", str(len(snapshot.logs))),
    ]
    cards = "".join(
        f'<div class="kpi"><div class="kpi-val">{val}</div><div class="kpi-lbl">{lbl}</div></div>'
        for lbl, val in items
    )
    return f'<section aria-label="Summary metrics"><div class="kpis">{cards}</div></section>'


def _render_finding_card(finding: Finding) -> str:
    """Render a single diagnostic finding card."""
    sev = finding.severity
    pids_str = ", ".join(str(p) for p in finding.pids) or "n/a"
    persist = f" | {escape(finding.persistence)}" if finding.persistence else ""
    daemon_html = (
        f'<p class="meta"><strong>{escape(finding.daemon_note)}</strong></p>'
        if finding.daemon_note
        else ""
    )
    refs_html = (
        '<p class="meta"><strong>Check it yourself:</strong> '
        + ", ".join(f"<code>{escape(ref)}</code>" for ref in finding.source_refs)
        + "</p>"
        if finding.source_refs
        else ""
    )
    return (
        f'<article class="card card-{sev}"><div><span class="badge b-{sev}">{sev.upper()}</span>'
        f"<strong>{escape(finding.title)}</strong> "
        f'<span class="meta">({escape(finding.rule_id)} | PIDs: {escape(pids_str)}{persist})'
        f"</span></div>{daemon_html}{refs_html}<p>{escape(finding.explanation)}</p>"
        f"<pre>{escape(chr(10).join(finding.evidence))}</pre>"
        f"<p><strong>Recommended fix:</strong> {escape(finding.fix)}</p></article>"
    )


def _render_findings(findings: list[Finding], show_all: bool) -> str:
    """Render diagnostic finding cards grouped in severity order."""
    visible = findings if show_all else [f for f in findings if f.severity != "low"]
    hidden_low = 0 if show_all else sum(1 for f in findings if f.severity == "low")
    note = (
        f'<p class="meta">{hidden_low} low-severity log notes (use --all)</p>' if hidden_low else ""
    )
    if not visible:
        return f"<section><h2>Findings</h2><p>No diagnostic issues detected.</p>{note}</section>"
    cards = "".join(_render_finding_card(f) for f in visible)
    return f"<section><h2>Findings ({len(visible)})</h2>{cards}{note}</section>"


def _render_threads(snapshot: Snapshot, involved_pids: set[int]) -> str:
    """Render the full thread table with involved PIDs highlighted and badged."""
    return (
        "<section><h2>Threads</h2>"
        '<div class="controls"><label for="thread-filter">Filter:</label>'
        '<input id="thread-filter" type="search" placeholder="pid, process, state..." '
        "oninput=\"filterTable('thread-filter', 'thread-table')\">"
        '<button id="clear-pid-btn" class="btn" style="display:none" '
        'onclick="clearPidFilter()">Clear PID filter</button></div>'
        '<table id="thread-table"><thead><tr>'
        '<th scope="col">PID</th><th scope="col">TID</th><th scope="col">Process</th>'
        '<th scope="col">Thread</th><th scope="col">Prio</th><th scope="col">State</th>'
        '<th scope="col">Blocked</th></tr></thead>'
        f"<tbody>{thread_rows_html(snapshot.threads, involved_pids)}</tbody></table></section>"
    )


def _select_timeline_events(logs: list[LogEvent], involved_pids: set[int]) -> list[LogEvent]:
    """Select the most relevant slog2 events for the timeline panel."""
    interesting = [
        ev for ev in logs if (ev.pid in involved_pids) or bool(_HIGHLIGHT_LOG_RE.search(ev.message))
    ]
    source = interesting if interesting else logs
    return source[-_MAX_TIMELINE_EVENTS:]


def _render_timeline(snapshot: Snapshot, involved_pids: set[int]) -> str:
    """Render the slog2 event timeline with highlighted anomaly rows."""
    events = _select_timeline_events(snapshot.logs, involved_pids)
    if not events:
        return "<section><h2>Slog2 Timeline</h2><p>No slog2 events captured.</p></section>"
    rows: list[str] = []
    for ev in events:
        hit = (ev.pid in involved_pids) or bool(_HIGHLIGHT_LOG_RE.search(ev.message))
        cls = ' class="log-hit"' if hit else ""
        tag = '<span class="badge b-medium">ALERT</span>' if hit else ""
        pid_part = f".{ev.pid}" if ev.pid is not None else ""
        rows.append(
            f"<tr{cls}><td>{escape(ev.timestamp)}</td>"
            f"<td>{escape(ev.bufset)}{pid_part}</td><td>{escape(ev.buffer)}</td>"
            f"<td>{tag}{escape(ev.message)}</td></tr>"
        )
    return (
        f"<section><h2>Slog2 Timeline (showing {len(events)} relevant events)</h2>"
        '<table id="slog2-table"><thead><tr><th scope="col">Time</th>'
        '<th scope="col">Bufset.PID</th><th scope="col">Buffer</th>'
        '<th scope="col">Message</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></section>"
    )


def _gate_badge_html(findings: list[Finding]) -> str:
    """Render the release gate status badge for the report header."""
    crit = sum(1 for f in findings if f.severity == "critical")
    high = sum(1 for f in findings if f.severity == "high")
    if crit + high == 0:
        return '<span class="badge b-ok">RELEASE GATE: PASS</span>'
    parts = ([f"{crit} critical"] if crit else []) + ([f"{high} high"] if high else [])
    return f'<span class="badge b-critical">RELEASE GATE: BLOCKED ({", ".join(parts)})</span>'


def _render_header(snapshot: Snapshot, mode: str, findings: list[Finding]) -> str:
    """Render semantic page header with target metadata and release gate badge."""
    release = escape(snapshot.info.release or "unknown")
    arch = escape(snapshot.info.cpu or "unknown")
    freemem = escape(snapshot.info.freemem or "n/a")
    captured = escape(snapshot.capture_time or "unknown")
    capture_path = escape(snapshot.source.replace("\\", "/"))
    source_kind = "hangwatchd (on-target) + pidin" if snapshot.has_daemon else "pidin only"
    return (
        '<header><div class="controls" style="justify-content:space-between">'
        f"<h1>Hangwatch Report {_gate_badge_html(findings)}</h1>"
        '<a href="app.html" class="btn">Try your own capture</a></div>'
        '<div class="meta">'
        f"<span><strong>Capture:</strong> {capture_path}</span>"
        f"<span><strong>Source:</strong> {source_kind}</span>"
        f"<span><strong>Target:</strong> QNX {release} ({arch})</span>"
        f"<span><strong>CPUs:</strong> {snapshot.ncpus}</span>"
        f"<span><strong>FreeMem:</strong> {freemem}</span>"
        f"<span><strong>Captured:</strong> {captured}</span>"
        f"<span><strong>Mode:</strong> {escape(mode)}</span>"
        "</div></header>"
    )


def render_html_report(
    snapshot: Snapshot,
    findings: list[Finding],
    options: ReportOptions | None = None,
) -> str:
    """Render a complete, single-file offline HTML diagnostic report."""
    opts = options or ReportOptions()
    involved_pids = {pid for finding in findings for pid in finding.pids}
    svg_html = render_wait_for_svg(snapshot, findings)
    stepper_bar, frames_script = render_stepper(snapshot, findings, involved_pids)
    verdict = build_verdict(findings)
    has_severe = any(f.severity in {"critical", "high"} for f in findings)
    verdict_cls = "verdict verdict-alert" if has_severe else "verdict"
    ai_text = (
        escape(opts.ai_explanation)
        if opts.ai_explanation
        else (
            "Offline mode active: displaying deterministic rule-based explanations and fixes above."
        )
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Hangwatch Report - {escape(snapshot.source.replace(chr(92), '/'))}</title>"
        f"<style>{REPORT_CSS}</style></head><body>"
        f"{_render_header(snapshot, opts.mode, findings)}<main>"
        f'<section aria-label="Verdict and wait-for graph">'
        f'<div class="{verdict_cls}">{escape(verdict)}</div>'
        f'{stepper_bar}<div id="svg-wrap" class="svg-wrap">{svg_html}</div></section>'
        f"{_render_kpis(snapshot, findings)}"
        f"{_render_findings(findings, opts.show_all)}"
        f"{_render_threads(snapshot, involved_pids)}"
        f"{_render_timeline(snapshot, involved_pids)}"
        f'<section><h2>Incident Analysis</h2><div class="ai-panel">{ai_text}</div></section>'
        f"</main>{frames_script}<script>{REPORT_JS}</script></body></html>"
    )
