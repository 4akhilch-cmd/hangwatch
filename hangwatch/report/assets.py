"""Inline CSS and JS assets for offline Hangwatch engineering-drawing HTML reports."""

from __future__ import annotations

from pathlib import Path

_THEME_CSS = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")

_REPORT_EXTRA_CSS = """
.table-wrap { overflow-x: auto; max-width: 100%; }
.tagline { font-family: var(--font-mono); color: var(--ink-60);
  font-size: 11px; margin: 4px 0 6px; }
.tagline a { color: var(--ink); text-decoration: underline; }
.meta { font-family: var(--font-mono); color: var(--ink-60); font-size: 11px;
  display: flex; flex-wrap: wrap; gap: 6px 14px; }
.verdict { background: var(--sheet); border: 1px solid var(--ink);
  border-left: 4px solid var(--green); border-radius: 2px; padding: 8px 12px;
  font-family: var(--font-mono); font-size: 13px; font-weight: 700; margin: 8px 0; }
.verdict-alert { border-left-color: var(--orange); color: var(--orange);
  background: var(--orange-bg); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 8px; margin: 8px 0 12px; }
.kpi { background: var(--sheet); border: 1px solid var(--rule);
  border-radius: 2px; padding: 6px 10px; }
.kpi-val { font-family: var(--font-mono); font-size: 20px; font-weight: 700; line-height: 1.2; }
.kpi-lbl { font-family: var(--font-head); color: var(--ink-60); font-size: 10.5px;
  letter-spacing: 0.08em; text-transform: uppercase; }
.card { background: var(--sheet); border: 1px solid var(--rule);
  border-left: 3px solid var(--ink-60);
  border-radius: 2px; padding: 10px 12px; margin-bottom: 8px; }
.card-critical, .card-high { border-left-color: var(--orange); }
.badge { display: inline-block; padding: 1px 6px; border-radius: 2px; font-family: var(--font-mono);
  font-size: 10.5px; font-weight: 700; letter-spacing: 0.04em; margin-right: 6px;
  border: 1px solid var(--ink-30); color: var(--ink); background: var(--paper);
  white-space: nowrap; }
.b-critical, .b-high, .b-still_present, .b-new, .b-involved {
  border-color: var(--orange); color: var(--orange); background: var(--orange-bg); }
.b-ok, .b-fixed { border-color: var(--green); color: var(--green); background: var(--green-bg); }
.b-medium, .b-low { border-color: var(--ink-30); color: var(--ink-60); }
pre { background: var(--paper); border: 1px solid var(--rule); border-radius: 2px; padding: 8px;
  overflow-x: auto; font-family: var(--font-mono); font-size: 11px;
  color: var(--ink); margin: 6px 0; }
.svg-wrap { background: var(--sheet); border: 1px solid var(--rule); border-radius: 2px;
  padding: 8px; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-family: var(--font-mono); font-size: 11.5px;
  background: var(--sheet); border: 1px solid var(--rule); }
th, td { padding: 5px 8px; border-bottom: 1px solid var(--rule);
  text-align: left; vertical-align: top; }
th { font-family: var(--font-head); font-size: 11px; letter-spacing: 0.08em;
  text-transform: uppercase; background: var(--paper); color: var(--ink-60);
  border-bottom: 1px solid var(--ink); }
tr.involved, tr.log-hit { background: var(--orange-bg); }
.ai-panel { background: var(--sheet); border: 1px solid var(--rule); border-radius: 2px;
  padding: 10px 12px; white-space: pre-wrap; font-family: var(--font-mono); font-size: 12px; }
.controls { margin-bottom: 6px; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
input[type="search"] { background: var(--sheet); color: var(--ink); border: 1px solid var(--ink-30);
  border-radius: 2px; padding: 3px 8px; min-width: 240px;
  font-family: var(--font-mono); font-size: 11.5px; }
.stepper { display: flex; gap: 5px; align-items: center; margin-bottom: 6px; flex-wrap: wrap; }
.btn { font-family: var(--font-mono); font-size: 11.5px; background: var(--sheet);
  color: var(--ink); border: 1px solid var(--ink-30); border-radius: 2px;
  padding: 3px 8px; cursor: pointer;
  text-decoration: none; display: inline-flex; align-items: center; }
.btn-active, .btn:hover { border-color: var(--ink); background: var(--ink); color: var(--paper); }
.verify-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 8px 0 10px; }
.verify-box { background: var(--sheet); border: 1px solid var(--rule); padding: 8px 12px;
  font-family: var(--font-mono); font-size: 11.5px; }
svg a, svg a[role="button"] { cursor: pointer; outline: none; text-decoration: none; }
svg a[role="button"]:focus rect { stroke: var(--orange); stroke-width: 2.5; }
@media (max-width: 760px) { .verify-cols { grid-template-columns: 1fr; } }
"""

REPORT_CSS = _THEME_CSS + _REPORT_EXTRA_CSS

FAVICON_DATA_URI = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='2' fill='%23F4F1EA' stroke='%231B1B1B' stroke-width='2'/%3E"
    "%3Ccircle cx='16' cy='16' r='8' fill='none' stroke='%231B1B1B' stroke-width='2.5'/%3E"
    "%3Ccircle cx='16' cy='16' r='3.5' fill='%23E8590C'/%3E%3C/svg%3E"
)

_PAGES = "https://4akhilch-cmd.github.io/hangwatch/"
REPORT_TAGLINE = (
    'Report by <a href="https://github.com/4akhilch-cmd/hangwatch">Hangwatch</a>: '
    "on-target QNX 8.0 hang detection (hangwatchd), explanation and verified fixes. "
    f'Real-capture examples: <a href="{_PAGES}live.html">live replay</a> · '
    f'<a href="{_PAGES}report.html">deadlocks</a> · '
    f'<a href="{_PAGES}inversion.html">priority inversion</a> · '
    f'<a href="{_PAGES}orphan.html">orphaned mutex</a> · '
    f'<a href="{_PAGES}hostage.html">hostage</a> · '
    f'<a href="{_PAGES}verify.html">fix verification</a>'
)

THEME_JS = """
function applyHwTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem('hw-theme', t); } catch (e) {}
  const btn = document.getElementById('hw-theme-btn');
  if (btn) btn.textContent = t === 'night' ? 'PAPER' : 'NIGHT';
}
function toggleHwTheme() {
  applyHwTheme(document.documentElement.dataset.theme === 'night' ? 'paper' : 'night');
}
(function () {
  const q = new URLSearchParams(location.search).get('theme');
  let saved = '';
  try { saved = localStorage.getItem('hw-theme') || ''; } catch (e) {}
  applyHwTheme(q === 'night' || (!q && saved === 'night') ? 'night' : 'paper');
})();
"""

REPORT_JS = (
    THEME_JS
    + """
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
)

SVG_DEFS = (
    "<defs>"
    '<marker id="arr-red" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--orange, #E8590C)"/></marker>'
    '<marker id="arr-amber" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--orange, #E8590C)"/></marker>'
    '<marker id="arr-blue" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--ink-60, #6B6A66)"/></marker>'
    '<pattern id="hw-hatch" width="8" height="8" patternUnits="userSpaceOnUse" '
    'patternTransform="rotate(45)">'
    '<line x1="0" y1="0" x2="0" y2="8" stroke="var(--ink-30, #B8B5AC)" stroke-width="1.5"/>'
    "</pattern></defs>"
)

EMPTY_SVG = (
    '<svg viewBox="0 0 760 84" width="100%" role="img" '
    'aria-label="No active hang incidents">'
    "<title>Incident Wait-For Graph</title>"
    '<rect x="12" y="12" width="736" height="60" rx="2" fill="var(--green-bg, #EBF5EE)" '
    'stroke="var(--green, #2B8A3E)" stroke-width="1.5"/>'
    '<text x="380" y="47" text-anchor="middle" fill="var(--green, #2B8A3E)" '
    'font-family="var(--font-mono, monospace)" font-size="13" font-weight="700">'
    "No active deadlock, mutex cycle, or thread starvation incidents."
    "</text></svg>"
)
