"""Self-contained, offline, accessible dark-theme HTML report renderer."""

from __future__ import annotations

import re
from html import escape

from hangwatch.model import Finding, LogEvent, Snapshot
from hangwatch.report.svg import render_wait_for_svg
from hangwatch.report.text import ReportOptions

_HIGHLIGHT_LOG_RE = re.compile(r"deadline|miss|error|fail|fatal|segv|abort", re.IGNORECASE)
_MAX_TIMELINE_EVENTS = 60

_CSS = """
:root {
  --bg: #0d1117; --surface: #161b22; --surface-alt: #1c2128; --border: #30363d;
  --text: #e6edf3; --muted: #9eaab7; --accent: #58a6ff;
  --crit: #f85149; --high: #f0883e; --med: #58a6ff; --low: #8b949e; --ok: #3fb950;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: system-ui, -apple-system, Segoe UI, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.5; }
header, main { max-width: 1160px; margin: 0 auto; padding: 1.25rem; }
header { border-bottom: 1px solid var(--border); }
h1 { margin: 0 0 0.4rem; font-size: 1.6rem; }
h2 { margin: 1.6rem 0 0.75rem; font-size: 1.2rem; border-bottom: 1px solid var(--border);
  padding-bottom: 0.35rem; }
.meta { color: var(--muted); font-size: 0.92rem; display: flex; flex-wrap: wrap; gap: 1rem; }
.verdict { background: var(--surface); border: 1px solid var(--border);
  border-left: 4px solid var(--ok); border-radius: 8px; padding: 0.85rem 1rem;
  font-size: 1.05rem; font-weight: 600; margin: 1rem 0 0.75rem; }
.verdict-alert { border-left-color: var(--crit); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 0.75rem; margin-top: 1rem; }
.kpi { background: var(--surface); border: 1px solid var(--border); border-radius: 8px;
  padding: 0.75rem 1rem; }
.kpi-val { font-size: 1.5rem; font-weight: 700; }
.kpi-lbl { color: var(--muted); font-size: 0.85rem; }
.card { background: var(--surface); border: 1px solid var(--border);
  border-left: 4px solid var(--low); border-radius: 8px; padding: 1rem; margin-bottom: 0.9rem; }
.card-critical { border-left-color: var(--crit); }
.card-high { border-left-color: var(--high); }
.card-medium { border-left-color: var(--med); }
.badge { display: inline-block; padding: 0.12rem 0.5rem; border-radius: 999px; font-size: 0.75rem;
  font-weight: 700; letter-spacing: 0.03em; margin-right: 0.5rem; color: #0d1117; }
.b-critical { background: var(--crit); }
.b-high { background: var(--high); }
.b-medium { background: var(--med); }
.b-low { background: var(--low); }
.b-involved { background: var(--high); }
pre { background: var(--bg); border: 1px solid var(--border); border-radius: 6px; padding: 0.7rem;
  overflow-x: auto; font-size: 0.83rem; color: #d2dae2; }
.svg-wrap { background: var(--surface); border: 1px solid var(--border); border-radius: 8px;
  padding: 0.75rem; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 0.85rem; background: var(--surface);
  border: 1px solid var(--border); }
th, td { padding: 0.45rem 0.6rem; border-bottom: 1px solid var(--border); text-align: left; }
th { background: var(--surface-alt); color: var(--text); font-weight: 600; }
tr.involved { background: #2b1d12; }
tr.log-hit { background: #261a14; }
.ai-panel { background: var(--surface); border: 1px solid var(--accent); border-radius: 8px;
  padding: 1rem; white-space: pre-wrap; font-size: 0.92rem; }
.controls { margin-bottom: 0.6rem; display: flex; gap: 0.6rem; align-items: center; }
input[type="search"] { background: var(--surface); color: var(--text);
  border: 1px solid var(--border); border-radius: 6px; padding: 0.35rem 0.6rem; min-width: 240px; }
"""

_JS = """
function filterTable(inputId, tableId) {
  const q = document.getElementById(inputId).value.toLowerCase();
  const rows = document.querySelectorAll('#' + tableId + ' tbody tr');
  rows.forEach(r => { r.style.display = r.textContent.toLowerCase().includes(q) ? '' : 'none'; });
}
"""


def build_verdict(findings: list[Finding]) -> str:
    """Compose a concise one-sentence verdict summarizing the top hang/starvation issues."""
    deadlocked_pids = {
        pid for f in findings if f.rule_id in {"deadlock", "mutex_deadlock"} for pid in f.pids
    }
    starved = sum(1 for f in findings if f.rule_id == "starvation")
    saturated = sum(1 for f in findings if f.rule_id == "server_saturation")
    missing_libs = sum(1 for f in findings if f.rule_id == "buildfile_missing_lib")
    parts: list[str] = []
    if deadlocked_pids:
        parts.append(f"{len(deadlocked_pids)} processes are deadlocked")
    if starved:
        noun = "thread is" if starved == 1 else "threads are"
        parts.append(f"{starved} control {noun} starved")
    if saturated:
        parts.append(f"{saturated} server(s) saturated")
    if missing_libs:
        parts.append(f"{missing_libs} required library missing from buildfiles")
    if not parts:
        return "No hangs, deadlocks, or thread starvation detected."
    return "; ".join(parts) + "."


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


def _render_findings(findings: list[Finding], show_all: bool) -> str:
    """Render diagnostic finding cards grouped in severity order."""
    visible = findings if show_all else [f for f in findings if f.severity != "low"]
    hidden_low = 0 if show_all else sum(1 for f in findings if f.severity == "low")
    note = (
        f'<p class="meta">{hidden_low} low-severity log notes (use --all)</p>'
        if hidden_low > 0
        else ""
    )
    if not visible:
        return f"<section><h2>Findings</h2><p>No diagnostic issues detected.</p>{note}</section>"
    cards: list[str] = []
    for finding in visible:
        sev = finding.severity
        evidence_html = escape("\n".join(finding.evidence))
        pids_str = ", ".join(str(p) for p in finding.pids) or "n/a"
        persist = f" | {escape(finding.persistence)}" if finding.persistence else ""
        cards.append(
            f'<article class="card card-{sev}">'
            f'<div><span class="badge b-{sev}">{sev.upper()}</span>'
            f"<strong>{escape(finding.title)}</strong> "
            f'<span class="meta">({escape(finding.rule_id)} | '
            f"PIDs: {escape(pids_str)}{persist})</span></div>"
            f"<p>{escape(finding.explanation)}</p>"
            f"<pre>{evidence_html}</pre>"
            f"<p><strong>Recommended fix:</strong> {escape(finding.fix)}</p>"
            "</article>"
        )
    return f"<section><h2>Findings ({len(visible)})</h2>{''.join(cards)}{note}</section>"


def _render_threads(snapshot: Snapshot, involved_pids: set[int]) -> str:
    """Render the full thread table with involved PIDs highlighted and badged."""
    rows: list[str] = []
    for t in snapshot.threads:
        is_inv = t.pid in involved_pids
        row_cls = ' class="involved"' if is_inv else ""
        flag = '<span class="badge b-involved">INVOLVED</span>' if is_inv else ""
        rows.append(
            f"<tr{row_cls}><td>{t.pid}</td><td>{t.tid}</td>"
            f"<td>{flag}{escape(t.process_name)}</td><td>{escape(t.thread_name)}</td>"
            f"<td>{t.prio}{escape(t.policy)}</td><td>{escape(t.state)}</td>"
            f"<td>{escape(t.blocked_raw)}</td></tr>"
        )
    return (
        "<section><h2>Threads</h2>"
        '<div class="controls"><label for="thread-filter">Filter:</label>'
        '<input id="thread-filter" type="search" placeholder="pid, process, state..." '
        "oninput=\"filterTable('thread-filter', 'thread-table')\"></div>"
        '<table id="thread-table"><thead><tr>'
        '<th scope="col">PID</th><th scope="col">TID</th><th scope="col">Process</th>'
        '<th scope="col">Thread</th><th scope="col">Prio</th><th scope="col">State</th>'
        '<th scope="col">Blocked</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></section>"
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
        '<table><thead><tr><th scope="col">Time</th><th scope="col">Bufset.PID</th>'
        '<th scope="col">Buffer</th><th scope="col">Message</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></section>"
    )


def _render_header(snapshot: Snapshot, mode: str) -> str:
    """Render semantic page header with target metadata."""
    release = escape(snapshot.info.release or "unknown")
    arch = escape(snapshot.info.cpu or "unknown")
    freemem = escape(snapshot.info.freemem or "n/a")
    captured = escape(snapshot.capture_time or "n/a")
    return (
        "<header><h1>Hangwatch Report</h1>"
        '<div class="meta">'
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
    svg_html = render_wait_for_svg(snapshot)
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
        f"<title>Hangwatch Report - {escape(snapshot.source)}</title>"
        f"<style>{_CSS}</style></head><body>"
        f"{_render_header(snapshot, opts.mode)}<main>"
        f'<section aria-label="Verdict and wait-for graph">'
        f'<div class="{verdict_cls}">{escape(verdict)}</div>'
        f'<div class="svg-wrap">{svg_html}</div></section>'
        f"{_render_kpis(snapshot, findings)}"
        f"{_render_findings(findings, opts.show_all)}"
        f"{_render_threads(snapshot, involved_pids)}"
        f"{_render_timeline(snapshot, involved_pids)}"
        f'<section><h2>Incident Analysis</h2><div class="ai-panel">{ai_text}</div></section>'
        f"</main><script>{_JS}</script></body></html>"
    )
