"""Inline CSS and JS assets for the offline Hangwatch HTML report."""

from __future__ import annotations

REPORT_CSS = """
:root {
  --bg: #0d1117; --surface: #161b22; --surface-alt: #1c2128; --border: #30363d;
  --text: #e6edf3; --muted: #9eaab7; --accent: #58a6ff;
  --crit: #f85149; --high: #f0883e; --med: #58a6ff; --low: #8b949e; --ok: #3fb950;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: system-ui, -apple-system, Segoe UI, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.5; overflow-x: hidden; }
.table-wrap { overflow-x: auto; max-width: 100%; }
header, main { max-width: 1160px; margin: 0 auto; padding: 1.25rem; }
header { border-bottom: 1px solid var(--border); }
h1 { margin: 0 0 0.4rem; font-size: 1.6rem; }
h2 { margin: 1.6rem 0 0.75rem; font-size: 1.2rem; border-bottom: 1px solid var(--border);
  padding-bottom: 0.35rem; }
.tagline { color: var(--muted); font-size: 0.9rem; margin: 0.2rem 0 0.6rem; }
.tagline a { color: inherit; }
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
.b-ok { background: var(--ok); }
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
.controls { margin-bottom: 0.6rem; display: flex; gap: 0.6rem;
  align-items: center; flex-wrap: wrap; }
input[type="search"] { background: var(--surface); color: var(--text);
  border: 1px solid var(--border); border-radius: 6px; padding: 0.35rem 0.6rem; min-width: 240px; }
.stepper { display: flex; gap: 0.45rem; align-items: center;
  margin-bottom: 0.65rem; flex-wrap: wrap; }
.btn { background: var(--surface-alt); color: var(--text); border: 1px solid var(--border);
  border-radius: 6px; padding: 0.3rem 0.65rem; cursor: pointer; font-size: 0.85rem; }
.btn-active, .btn:hover { border-color: var(--accent); color: var(--accent); }
svg a[role="button"] { cursor: pointer; outline: none; }
svg a[role="button"]:focus rect { stroke: #ffffff; stroke-width: 2.5; }
@media (prefers-color-scheme: light) {
  :root {
    --bg: #ffffff; --surface: #f6f8fa; --surface-alt: #eaeef2; --border: #d0d7de;
    --text: #1f2328; --muted: #57606a; --accent: #0969da;
    --crit: #cf222e; --high: #bc4c00; --med: #0969da; --low: #57606a; --ok: #1a7f37;
  }
  .badge { color: #ffffff; }
  pre { background: #f6f8fa; color: #1f2328; }
  tr.involved { background: #fff1e5; }
  tr.log-hit { background: #ffebe9; }
}
@media print {
  body { background: #ffffff; color: #000000; }
  .controls, .stepper, .btn, input { display: none !important; }
  .card, .verdict, .svg-wrap { break-inside: avoid; border-color: #999999; }
}
"""

FAVICON_DATA_URI = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='6' fill='%230d1117'/%3E"
    "%3Ccircle cx='16' cy='16' r='10' fill='none' stroke='%2358a6ff' stroke-width='3'/%3E"
    "%3Ccircle cx='16' cy='16' r='4' fill='%23f85149'/%3E%3C/svg%3E"
)

_PAGES = "https://4akhilch-cmd.github.io/hangwatch/"
REPORT_TAGLINE = (
    'Report by <a href="https://github.com/4akhilch-cmd/hangwatch">Hangwatch</a>: '
    "on-target QNX 8.0 hang detection (hangwatchd), explanation and verified fixes. "
    f'Real-capture examples: <a href="{_PAGES}">deadlocks</a> · '
    f'<a href="{_PAGES}inversion.html">priority inversion</a> · '
    f'<a href="{_PAGES}orphan.html">orphaned mutex</a> · '
    f'<a href="{_PAGES}hostage.html">hostage</a> · '
    f'<a href="{_PAGES}verify.html">fix verification</a>'
)

REPORT_JS = """
function filterTable(inputId, tableId) {
  const q = document.getElementById(inputId).value.toLowerCase();
  const rows = document.querySelectorAll('#' + tableId + ' tbody tr');
  rows.forEach(r => { r.style.display = r.textContent.toLowerCase().includes(q) ? '' : 'none'; });
}
function filterByPid(pid) {
  const inp = document.getElementById('thread-filter');
  if (inp) { inp.value = String(pid); filterTable('thread-filter', 'thread-table'); }
  const logRows = document.querySelectorAll('#slog2-table tbody tr');
  logRows.forEach(r => {
    r.style.display = r.textContent.includes(String(pid)) ? '' : 'none';
  });
  const btn = document.getElementById('clear-pid-btn');
  if (btn) btn.style.display = 'inline-block';
}
function clearPidFilter() {
  const inp = document.getElementById('thread-filter');
  if (inp) { inp.value = ''; filterTable('thread-filter', 'thread-table'); }
  document.querySelectorAll('#slog2-table tbody tr').forEach(r => { r.style.display = ''; });
  const btn = document.getElementById('clear-pid-btn');
  if (btn) btn.style.display = 'none';
}
function selectFrame(idx) {
  const el = document.getElementById('hw-frames');
  if (!el) return;
  const frames = JSON.parse(el.textContent);
  const frame = frames[idx];
  if (!frame) return;
  const wrap = document.getElementById('svg-wrap');
  if (wrap) wrap.innerHTML = frame.svg;
  const tbody = document.querySelector('#thread-table tbody');
  if (tbody) tbody.innerHTML = frame.rows_html;
  document.querySelectorAll('.step-btn').forEach((b, i) => {
    b.classList.toggle('btn-active', i === idx);
    b.setAttribute('aria-pressed', i === idx ? 'true' : 'false');
  });
}
"""

SVG_DEFS = (
    "<defs>"
    '<marker id="arr-red" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="#f85149"/></marker>'
    '<marker id="arr-amber" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="#f0883e"/></marker>'
    '<marker id="arr-blue" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="#58a6ff"/></marker>'
    "</defs>"
)

EMPTY_SVG = (
    '<svg viewBox="0 0 760 84" width="100%" role="img" '
    'aria-label="No active hang incidents">'
    "<title>Incident Wait-For Graph</title>"
    '<text x="380" y="47" text-anchor="middle" fill="#3fb950" font-size="14" '
    'font-weight="600">No active deadlock, mutex cycle, or thread starvation incidents.'
    "</text></svg>"
)
