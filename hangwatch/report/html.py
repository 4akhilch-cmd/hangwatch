"""Self-contained, offline, accessible dark-theme HTML report renderer."""

from __future__ import annotations

import re
from html import escape

from hangwatch.model import Finding, ReportOptions, Snapshot
from hangwatch.report.assets import FAVICON_DATA_URI, REPORT_CSS, REPORT_JS, REPORT_TAGLINE
from hangwatch.report.stepper import render_stepper, thread_rows_html
from hangwatch.report.svg import render_wait_for_svg

_HIGHLIGHT_LOG_RE = re.compile(r"deadline|miss|error|fail|fatal|segv|abort", re.IGNORECASE)
_MAX_TIMELINE_EVENTS = 60


def _deadlock_phrase(ipc_count: int, mutex_count: int) -> str:
    """Format the deadlock portion of the verdict from IPC and mutex finding counts."""
    total = ipc_count + mutex_count
    parts = ([f"{ipc_count} IPC"] if ipc_count else []) + (
        [f"{mutex_count} mutex"] if mutex_count else []
    )
    return f"{total} {'deadlock' if total == 1 else 'deadlocks'} ({', '.join(parts)})"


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


_VERDICT_RULES: tuple[tuple[str, str, str], ...] = (
    ("orphaned_mutex", "orphaned mutex", "orphaned mutexes"),
    ("priority_inversion", "priority inversion", "priority inversions"),
    ("hostage", "hostage client", "hostage clients"),
    ("starvation", "starved control thread", "starved control threads"),
    ("server_saturation", "saturated server", "saturated servers"),
    ("buildfile_missing_lib", "missing shared library", "missing shared libraries"),
)


def build_verdict(findings: list[Finding]) -> str:
    """Compose an exact one-sentence verdict from finding counts by rule."""
    ipc_count = sum(1 for f in findings if f.rule_id == "deadlock")
    mutex_count = sum(1 for f in findings if f.rule_id == "mutex_deadlock")
    parts: list[str] = []
    if ipc_count + mutex_count > 0:
        parts.append(_deadlock_phrase(ipc_count, mutex_count))
    for rule_id, singular, plural in _VERDICT_RULES:
        count = sum(1 for f in findings if f.rule_id == rule_id)
        if count:
            parts.append(f"{count} {singular if count == 1 else plural}")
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
        f'<div class="kpi"><div class="kpi-val">{v}</div><div class="kpi-lbl">{k}</div></div>'
        for k, v in items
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
        '<div class="table-wrap"><table id="thread-table"><thead><tr>'
        '<th scope="col">PID</th><th scope="col">TID</th><th scope="col">Process</th>'
        '<th scope="col">Thread</th><th scope="col">Prio</th><th scope="col">State</th>'
        '<th scope="col">Blocked</th></tr></thead>'
        f"<tbody>{thread_rows_html(snapshot.threads, involved_pids)}</tbody></table></div>"
        "</section>"
    )


def _render_timeline(snapshot: Snapshot, involved_pids: set[int]) -> str:
    """Render the slog2 event timeline with highlighted anomaly rows."""
    interesting = [
        e for e in snapshot.logs if (e.pid in involved_pids) or _HIGHLIGHT_LOG_RE.search(e.message)
    ]
    events = (interesting or snapshot.logs)[-_MAX_TIMELINE_EVENTS:]
    if not events:
        return "<section><h2>Slog2 Timeline</h2><p>No slog2 events captured.</p></section>"
    rows: list[str] = []
    for ev in events:
        hit = (ev.pid in involved_pids) or bool(_HIGHLIGHT_LOG_RE.search(ev.message))
        cls, tag = (
            (' class="log-hit"', '<span class="badge b-medium">ALERT</span>') if hit else ("", "")
        )
        pid_part = f".{ev.pid}" if ev.pid is not None else ""
        rows.append(
            f"<tr{cls}><td>{escape(ev.timestamp)}</td><td>{escape(ev.bufset)}{pid_part}</td>"
            f"<td>{escape(ev.buffer)}</td><td>{tag}{escape(ev.message)}</td></tr>"
        )
    return (
        f"<section><h2>Slog2 Timeline (showing {len(events)} relevant events)</h2>"
        '<div class="table-wrap"><table id="slog2-table"><thead><tr><th scope="col">Time</th>'
        '<th scope="col">Bufset.PID</th><th scope="col">Buffer</th>'
        f'<th scope="col">Message</th></tr></thead><tbody>{"".join(rows)}</tbody>'
        "</table></div></section>"
    )


def _gate_badge_html(findings: list[Finding]) -> str:
    """Render the release gate status stamp for the report header."""
    crit = sum(1 for f in findings if f.severity == "critical")
    high = sum(1 for f in findings if f.severity == "high")
    if crit + high == 0:
        return '<span class="hw-stamp">RELEASE GATE: PASS</span>'
    parts = ([f"{crit} critical"] if crit else []) + ([f"{high} high"] if high else [])
    return (
        f'<span class="hw-stamp hw-stamp-blocked">RELEASE GATE: BLOCKED ({", ".join(parts)})</span>'
    )


def _render_header(snapshot: Snapshot, mode: str, findings: list[Finding]) -> str:
    """Render semantic page header with target metadata and release gate stamp."""
    info = snapshot.info
    src = "hangwatchd (on-target) + pidin" if snapshot.has_daemon else "pidin only"
    meta_items = [
        ("Capture", snapshot.source.replace("\\", "/")),
        ("Source", src),
        ("Target", f"QNX {info.release or 'unknown'} ({info.cpu or 'unknown'})"),
        ("CPUs", str(snapshot.ncpus)),
        ("FreeMem", info.freemem or "n/a"),
        ("Captured", snapshot.capture_time or "unknown"),
        ("Mode", mode),
    ]
    if snapshot.symbol_binaries:
        meta_items.insert(
            2, ("ELF Symbols", f"names the mutex ({len(snapshot.symbol_binaries)} binaries)")
        )
    spans = "".join(f"<span><strong>{k}:</strong> {escape(v)}</span>" for k, v in meta_items)
    trace_html = (
        f'<div class="meta"><span><strong>Kernel trace captured on target:</strong> '
        f"{escape(snapshot.trace_path)} (open in Momentics System Profiler)</span></div>"
        if snapshot.trace_path
        else ""
    )
    return (
        '<header class="hw-header" style="display:block">'
        '<div class="controls" style="justify-content:space-between;margin-bottom:4px">'
        f'<div class="hw-brand"><h1 class="hw-title">HANGWATCH REPORT</h1>'
        f"{_gate_badge_html(findings)}</div>"
        '<div class="hw-controls">'
        '<a href="app.html" class="hw-btn">Try your own capture</a>'
        '<button id="hw-theme-btn" class="hw-btn" type="button" '
        'onclick="toggleHwTheme()">NIGHT</button></div></div>'
        f'<p class="tagline">{REPORT_TAGLINE}</p>'
        f'<div class="meta">{spans}</div>{trace_html}</header>'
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
    ai_text = escape(
        opts.ai_explanation
        or "Offline mode active: displaying deterministic rule-based explanations and fixes above."
    )
    tb = (
        '<div class="hw-titleblock" aria-label="Drawing title block">'
        '<div class="hw-tb-cell"><span class="hw-tb-lbl">DOCUMENT</span>'
        "<strong>INCIDENT DATASHEET</strong></div>"
        f'<div class="hw-tb-cell"><span class="hw-tb-lbl">CAPTURE</span>'
        f"{escape(snapshot.source.replace(chr(92), '/'))}</div>"
        '<div class="hw-tb-cell"><span class="hw-tb-lbl">SHEET</span>2 OF 4</div>'
        '<div class="hw-tb-cell"><span class="hw-tb-lbl">REV</span>QL9</div></div>'
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="description" content="Hangwatch QNX Neutrino 8.0 diagnostic report.">'
        f'<link rel="icon" href="{FAVICON_DATA_URI}">'
        f"<title>Hangwatch Report - {escape(snapshot.source.replace(chr(92), '/'))}</title>"
        f'<style>{REPORT_CSS}</style></head><body><div class="hw-sheet">'
        f"{_render_header(snapshot, opts.mode, findings)}<main>"
        f'<section class="hw-fig" aria-label="Verdict and wait-for graph">'
        '<div class="hw-fig-head"><h2 class="hw-fig-title">'
        "FIG. 1 — WAIT-FOR &amp; LOCK OWNERSHIP GRAPH</h2>"
        '<span class="hw-fig-sub">CLICK NODE TO FILTER TABLES</span></div>'
        f'<div class="{verdict_cls}">{escape(verdict)}</div>'
        f'{stepper_bar}<div id="svg-wrap" class="svg-wrap">{svg_html}</div></section>'
        f"{_render_kpis(snapshot, findings)}"
        f"{_render_findings(findings, opts.show_all)}"
        f"{_render_threads(snapshot, involved_pids)}"
        f"{_render_timeline(snapshot, involved_pids)}"
        f'<section class="hw-fig" style="margin-top:10px">'
        '<div class="hw-fig-head"><h2 class="hw-fig-title">INCIDENT ANALYSIS</h2></div>'
        f'<div class="ai-panel">{ai_text}</div></section>{tb}'
        f"</main></div>{frames_script}<script>{REPORT_JS}</script></body></html>"
    )
