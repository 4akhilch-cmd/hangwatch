"""Inline CSS and JS assets for offline Hangwatch HTML reports (Visual Identity v2)."""

from __future__ import annotations

from pathlib import Path

_THEME_CSS = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")

_REPORT_EXTRA_CSS = """
.table-wrap { overflow-x: auto; max-width: 100%; }
.tagline { font-size: 13.5px; color: var(--muted); margin: 6px 0 10px; max-width: 72ch; }
.tagline a { color: var(--accent); font-weight: 500; }
.meta { font-size: 13px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 6px 16px; }
.meta strong { color: var(--text); font-weight: 600; }
.verdict { background: var(--ok-bg); border: 1px solid var(--ok); border-radius: 10px;
  padding: 12px 16px; font-size: 15px; font-weight: 600; color: var(--ok); margin: 12px 0; }
.verdict-alert { border-color: var(--crit); color: var(--crit); background: var(--crit-bg); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 12px; margin: 14px 0 20px; }
.kpi { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px 16px; }
.kpi-val { font-family: var(--font-sans); font-size: 28px; font-weight: 700;
  font-variant-numeric: tabular-nums; line-height: 1.15; color: var(--text); }
.kpi-lbl { font-size: 11.5px; font-weight: 600; letter-spacing: 0.06em;
  text-transform: uppercase; color: var(--muted); margin-top: 4px; }
h2.sec-h2 { font-size: 22px; font-weight: 700; letter-spacing: -0.015em; margin: 24px 0 12px; }
.card { background: var(--bg); border: 1px solid var(--border); border-left: 3px solid var(--muted);
  border-radius: 10px; box-shadow: var(--card-shadow); padding: 16px 20px; margin-bottom: 12px; }
.card-critical, .card-high { border-left-color: var(--crit); }
.badge { display: inline-flex; align-items: center; padding: 2px 9px; border-radius: 999px;
  font-size: 11.5px; font-weight: 600; margin-right: 8px; white-space: nowrap;
  color: var(--muted); background: var(--surface); border: 1px solid var(--border); }
.b-critical, .b-high, .b-still_present, .b-new, .b-involved {
  border-color: transparent; color: var(--crit); background: var(--crit-bg); }
.b-ok, .b-fixed { border-color: transparent; color: var(--ok); background: var(--ok-bg); }
.b-medium { border-color: transparent; color: var(--warn); background: var(--warn-bg); }
.b-low { border-color: transparent; color: var(--muted); background: var(--surface); }
pre { background: var(--surface); border: 1px solid var(--border); border-radius: 8px;
  padding: 10px 12px; overflow-x: auto; font-size: 12.5px; color: var(--text); margin: 8px 0; }
.svg-wrap { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; background: var(--bg);
  border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }
th, td { padding: 8px 12px; border-bottom: 1px solid var(--border);
  text-align: left; vertical-align: top; }
th { font-size: 11.5px; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
  background: var(--surface); color: var(--muted); }
tr.involved, tr.log-hit { background: var(--crit-bg); }
.ai-panel { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 14px 16px; white-space: pre-wrap; font-size: 14px; line-height: 1.6; max-width: 78ch; }
.controls { margin-bottom: 10px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
input[type="search"] { background: var(--bg); color: var(--text); border: 1px solid var(--border);
  border-radius: 8px; padding: 6px 10px; min-width: 260px; font-size: 13px; }
.stepper { display: flex; gap: 6px; align-items: center; margin-bottom: 10px; flex-wrap: wrap; }
.btn { font-family: var(--font-sans); font-size: 13px; font-weight: 500; background: var(--bg);
  color: var(--text); border: 1px solid var(--border); border-radius: 8px;
  padding: 5px 12px; cursor: pointer; text-decoration: none; display: inline-flex; }
.btn-active, .btn:hover { border-color: var(--accent); background: var(--accent); color: #FFFFFF; }
.verify-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 12px 0; }
.verify-box { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px 16px; font-family: var(--font-mono); font-size: 13px; }
svg a, svg a[role="button"] { cursor: pointer; outline: none; text-decoration: none; }
svg a[role="button"]:focus rect { stroke: var(--accent); stroke-width: 2.5; }
@media (max-width: 760px) { .verify-cols { grid-template-columns: 1fr; } }
@media (max-width: 640px) {
  .badge { white-space: normal; }
  .card, .card h3, .card p, .card code, .verdict, .hw-fig { overflow-wrap: anywhere; }
  input[type="search"] { min-width: 0; width: 100%; }
}
"""

REPORT_CSS = _THEME_CSS + _REPORT_EXTRA_CSS

FAVICON_DATA_URI = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='8' fill='%230B0D12'/%3E"
    "%3Ccircle cx='16' cy='16' r='8' fill='none' stroke='%23818CF8' stroke-width='2.5'/%3E"
    "%3Ccircle cx='16' cy='16' r='3.5' fill='%23F87171'/%3E%3C/svg%3E"
)

_PAGES = "https://4akhilch-cmd.github.io/hangwatch/"
SITE_FOOTER_HTML = (
    '<footer class="hw-footer"><div class="hw-footer-links">'
    "<strong>Hangwatch</strong>"
    '<a href="https://github.com/4akhilch-cmd/hangwatch">GitHub repo</a>'
    '<a href="https://github.com/4akhilch-cmd/hangwatch/releases/tag/v1.0.0">Release v1.0.0</a>'
    '<a href="https://github.com/qnx/codelabs/pull/163">Codelab PR #163</a>'
    "<span>MIT licence</span>"
    "<span>Tested on QNX 8.0 (QEMU x86_64) &mdash; 55/55 matrix runs</span></div>"
    '<p class="hw-footer-tm">QNX is a trademark of BlackBerry Limited. '
    "Hangwatch is an independent project and is not affiliated with or endorsed by "
    "BlackBerry/QNX.</p></footer>"
)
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
  const norm = (t === 'dark' || t === 'night') ? 'dark' : 'light';
  document.documentElement.dataset.theme = norm;
  try { localStorage.setItem('hw-theme', norm); } catch (e) {}
  const btn = document.getElementById('hw-theme-btn');
  if (btn) btn.textContent = norm === 'dark' ? 'Light' : 'Dark';
}
function toggleHwTheme() {
  applyHwTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
}
(function () {
  const q = new URLSearchParams(location.search).get('theme');
  let saved = '';
  try { saved = localStorage.getItem('hw-theme') || ''; } catch (e) {}
  const isDark = q === 'dark' || q === 'night' || (!q && (saved === 'dark' || saved === 'night'));
  applyHwTheme(isDark ? 'dark' : 'light');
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
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--crit, #DC2626)"/></marker>'
    '<marker id="arr-amber" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--crit, #DC2626)"/></marker>'
    '<marker id="arr-blue" viewBox="0 0 10 10" refX="9" refY="5" '
    'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent, #4F46E5)"/></marker>'
    '<pattern id="hw-hatch" width="8" height="8" patternUnits="userSpaceOnUse" '
    'patternTransform="rotate(45)">'
    '<line x1="0" y1="0" x2="0" y2="8" stroke="var(--stopped, #64748B)" '
    'stroke-width="1.2" opacity="0.35"/></pattern></defs>'
)

EMPTY_SVG = (
    '<svg viewBox="0 0 760 84" width="100%" role="img" '
    'aria-label="No active hang incidents">'
    "<title>Incident Wait-For Graph</title>"
    '<rect x="12" y="12" width="736" height="60" rx="10" fill="var(--ok-bg, rgba(21,128,61,0.09))" '
    'stroke="var(--ok, #15803D)" stroke-width="1.2"/>'
    '<text x="380" y="47" text-anchor="middle" fill="var(--ok, #15803D)" '
    'font-family="var(--font-sans, sans-serif)" font-size="14" font-weight="600">'
    "No active deadlock, mutex cycle, or thread starvation incidents."
    "</text></svg>"
)
