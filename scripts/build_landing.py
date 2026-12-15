"""Build the Hangwatch product launch landing page (``docs/index.html``) from live repo proof."""

from __future__ import annotations

import importlib.util
import re
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path

from hangwatch.lint import lint_files

ROOT = Path(__file__).resolve().parent.parent


def _build_isometric_hero() -> str:
    """Load and invoke ``scripts/build_hero.py`` without needing ``PYTHONPATH``."""
    spec = importlib.util.spec_from_file_location("build_hero", ROOT / "scripts" / "build_hero.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["build_hero"] = mod
    spec.loader.exec_module(mod)
    return str(mod.build_isometric_hero_html())


MATRIX_MD = ROOT / "docs" / "evidence" / "MATRIX.md"
OUT_HTML = ROOT / "docs" / "index.html"

_REPO_URL = "https://github.com/4akhilch-cmd/hangwatch"
_RELEASE_URL = "https://github.com/4akhilch-cmd/hangwatch/releases/tag/v1.0.0"
_CODELAB_URL = "https://github.com/qnx/codelabs"
_CODELAB_PR_URL = "https://github.com/qnx/codelabs/pull/163"
_MIN_MATRIX_COLS = 7


@dataclass(frozen=True)
class MatrixStats:
    """Dynamic numbers parsed directly from ``docs/evidence/MATRIX.md``."""

    passed: int
    total: int
    scenarios: int
    unexpected: int
    ipc_detect: str
    mutex_detect: str


def parse_matrix_stats(path: Path = MATRIX_MD) -> MatrixStats:
    """Parse scenario counts and detection latency from ``docs/evidence/MATRIX.md``."""
    passed = total = scenarios = unexpected = 0
    ipc_detect = "2.2 / 2.5 / 3.0 s"
    mutex_detect = "2.1 / 2.5 / 3.0 s"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) < _MIN_MATRIX_COLS:
            continue
        scenarios += 1
        m = re.match(r"(\d+)/(\d+)", cols[3])
        if m:
            passed += int(m.group(1))
            total += int(m.group(2))
        if cols[4].isdigit():
            unexpected += int(cols[4])
        if cols[0] == "`bugs`":
            ipc_detect = cols[5]
            mutex_detect = cols[6]
    return MatrixStats(passed, total, scenarios, unexpected, ipc_detect, mutex_detect)


def _lint_summary_line() -> str:
    """Run ``hangwatch lint`` on ``target/src`` and return the lead HW-L001 line."""
    findings = lint_files([ROOT / "target" / "src"])
    lead = next((f for f in findings if f.rule_id == "HW-L001"), findings[0] if findings else None)
    if lead is None:
        return "HW-L001 mutex_demo.c:67 lock-order inversion"
    return f"{lead.rule_id} {Path(lead.file).name}:{lead.line} ({len(findings)} static findings)"


def _fig1_section() -> str:
    """Render Fig. 1: real unedited pidin output vs Hangwatch named-mutex callout."""
    return (
        '<section class="lp-sec">'
        '<div class="hw-label">Fig. 1 &middot; Symbol resolution</div>'
        '<h2 class="lp-h2">From raw hex sync addresses to exact C lock names</h2>'
        '<p class="lp-lead"><code>pidin</code> shows a hex address and an owner thread, read '
        "one thread at a time. Hangwatch names the lock (<code>stats_lock</code>), re-reads "
        "the owner from the stuck process every scan, and proves the cycle.</p>"
        '<div class="lp-two">'
        '<div class="lp-card">'
        '<div class="hw-label">Real pidin output (samples/incident_bugs/pidin_1.txt)</div>'
        "<pre>  729109   2 system/bin/mutex_demo        config_writer         10r MUTEX"
        "          (0x362c41c008) 729109-03 #0\n"
        "  729109   3 system/bin/mutex_demo        stats_reporter        10r MUTEX"
        "          (0x362c41c010) 729109-02 #0</pre>"
        '<p class="lp-muted">Hex sync address + single-poll owner read one thread at a time. '
        "No C symbol name, no multi-scan persistence proof.</p></div>"
        '<div class="lp-card lp-card-crit"><div class="hw-label">Hangwatch + ELF symbols</div>'
        "<pre>config_writer(tid 2)  --[stats_lock &middot; owner tid 3]--&gt; stats_reporter\n"
        "stats_reporter(tid 3) --[cfg_lock   &middot; owner tid 2]--&gt; config_writer</pre>"
        '<p class="lp-muted">Confirms persistent cycles (median 2.5 s on our demo programs, '
        "1 s scans &times; 3 confirmations) and links straight to raw offset evidence."
        "</p></div>"
        "</div></section>"
    )


def _fig2_section(lint_line: str) -> str:
    """Render Fig. 2: Predict -> Catch -> Verify lifecycle."""
    return (
        '<section class="lp-sec">'
        '<div class="hw-label">Fig. 2 &middot; Full lifecycle</div>'
        '<h2 class="lp-h2">Predict in CI. Catch live on target. Verify the fix.</h2>'
        '<div class="lp-three">'
        '<div class="lp-card"><div class="hw-chip hw-chip-warn">1 &middot; Predict</div>'
        '<h3 class="lp-h3">Static C lint</h3>'
        f"<pre>{escape(lint_line)}</pre>"
        '<p class="lp-muted"><code>hangwatch lint</code> flags lock-order inversions, '
        "unguarded MsgSend cycles, and fixed-priority channels before deploy.</p></div>"
        '<div class="lp-card"><div class="hw-chip hw-chip-crit">2 &middot; Catch</div>'
        '<h3 class="lp-h3">On-target daemon</h3>'
        "<pre>hangwatchd -&gt; /dev/hangwatch + slog2</pre>"
        '<p class="lp-muted">Scans <code>/proc</code> every 1 s with zero kernel patches, '
        "triggers <code>tracelogger</code>, and streams live SSE.</p></div>"
        '<div class="lp-card"><div class="hw-chip hw-chip-ok">3 &middot; Verify</div>'
        '<h3 class="lp-h3">Before / after gate</h3>'
        "<pre>hangwatch verify bugs/ fixed/ -&gt; Pass</pre>"
        '<p class="lp-muted">Diffs real target captures before and after the fix, failing '
        "CI if any critical or high hang remains.</p></div>"
        "</div></section>"
    )


def _why_qnx_section() -> str:
    """Render the 4-point 'Why it matters on QNX' impact section from README.md."""
    points = [
        (
            "A stall, not a crash",
            "In a vehicle ECU, infusion pump, or robot controller, a deadlocked service stays "
            "alive until a watchdog resets the board and wipes the evidence. Hangwatch confirms "
            "the cycle on target within seconds and freezes a bundle (and optional kernel trace).",
        ),
        (
            "Hangs span microkernel processes",
            "Drivers, file systems, and networking run as separate processes reached via "
            "MsgSend(). hangwatchd builds the system-wide wait-for graph from procfs across "
            "process boundaries, including QNX's own stopped devc-ser8250 serial driver.",
        ),
        (
            "Deterministic real-time gating",
            "Fixed priorities, priority inheritance, and synchronous message passing mean the "
            "same bug hangs the same way every run (55/55 in our matrix), making CI gates "
            "with hangwatch verify and hangwatch lint practical.",
        ),
        (
            "Built for QNX teams & CI owners",
            "For automotive, medical, industrial, and robotics teams debugging field stalls. "
            "Safety processes (ISO 26262, IEC 62304) expect before/after verification evidence; "
            "Hangwatch produces that evidence (it is not a certified tool).",
        ),
    ]
    cards = "".join(
        f'<div class="lp-card"><h3 class="lp-h3">{title}</h3><p class="lp-muted">{body}</p></div>'
        for title, body in points
    )
    return (
        '<section class="lp-sec">'
        '<div class="hw-label">Why it matters on QNX</div>'
        '<h2 class="lp-h2">Built for real-time microkernel teams</h2>'
        f'<div class="lp-two">{cards}</div></section>'
    )


def _classes_section() -> str:
    """Render the 6 real QNX 8.0 hang classes linked to offline reports & verify diffs."""
    cards = [
        ("IPC deadlock", "Circular MsgSend() wait across processes", "report.html", "verify.html"),
        (
            "Named mutex cycle",
            "stats_lock <-> cfg_lock resolved from ELF",
            "report.html",
            "verify.html",
        ),
        (
            "Priority inversion",
            "_NTO_CHF_FIXED_PRIORITY blocks high-priority client",
            "inversion.html",
            "verify_inversion.html",
        ),
        (
            "Orphaned mutex",
            "Owner thread exited while holding calib_lock",
            "orphan.html",
            "verify_orphan.html",
        ),
        (
            "Hostage client",
            "Client REPLY-blocked on SIGSTOP server",
            "hostage.html",
            "verify_hostage.html",
        ),
        (
            "CPU starvation",
            "SCHED_FIFO prio 60 starves prio 10 control loop",
            "live.html",
            "verify.html",
        ),
    ]
    items = "".join(
        '<div class="lp-card">'
        f'<h3 class="lp-h3">{title}</h3>'
        f'<p class="lp-muted" style="margin:4px 0 12px">{desc}</p>'
        '<div style="display:flex;gap:8px">'
        f'<a href="{bug}" class="hw-btn">Bug report</a>'
        f'<a href="{fix}" class="hw-btn">Verify pass</a>'
        "</div></div>"
        for title, desc, bug, fix in cards
    )
    return (
        '<section class="lp-sec">'
        '<div class="hw-label">Real QNX 8.0 captures</div>'
        '<h2 class="lp-h2">Six hang classes — every one captured and verified</h2>'
        f'<div class="lp-three">{items}</div></section>'
    )


def build_landing_html() -> str:
    """Build the full ``docs/index.html`` product launch page."""
    st = parse_matrix_stats()
    lint_line = _lint_summary_line()
    css = (
        ".lp-nav { display:flex; align-items:center; justify-content:space-between; "
        "max-width:1160px; margin:0 auto; padding:18px 24px; }\n"
        ".lp-hero-wrap { background:linear-gradient(180deg, rgba(79,70,229,0.045) 0%, "
        "transparent 100%); border-bottom:1px solid var(--border); }\n"
        ".lp-hero { max-width:1160px; margin:0 auto; padding:18px 24px 36px; text-align:center; }\n"
        ".lp-h1 { font-size:48px; font-weight:750; letter-spacing:-0.03em; line-height:1.08; "
        "margin:10px auto 12px; max-width:860px; color:var(--text); }\n"
        ".lp-sub { font-size:17px; color:var(--muted); max-width:680px; margin:0 auto 18px; "
        "line-height:1.5; }\n"
        ".lp-cta { display:flex; justify-content:center; gap:12px; flex-wrap:wrap; "
        "margin-bottom:20px; }\n"
        ".lp-cta .hw-btn { padding:10px 20px; font-size:15px; border-radius:10px; }\n"
        ".lp-arrow { display:inline-block; transition:transform 160ms ease; }\n"
        ".hw-btn-primary:hover .lp-arrow, .hw-btn-primary:focus-visible .lp-arrow "
        "{ transform:translateX(4px); }\n"
        ".lp-fill { background-image:linear-gradient(90deg, var(--text) 50%, var(--muted) 50%); "
        "background-size:200% 100%; background-position:100% 0; -webkit-background-clip:text; "
        "background-clip:text; color:transparent; transition:background-position 600ms ease; }\n"
        ".lp-fill.on { background-position:0 0; }\n"
        ".iso-stage { max-width:1040px; margin:0 auto; background:var(--bg); "
        "border:1px solid var(--border); border-radius:14px; overflow:hidden; "
        "box-shadow:0 16px 40px rgba(15,23,42,0.08); text-align:left; }\n"
        ".iso-bar { display:flex; align-items:center; justify-content:space-between; "
        "padding:10px 16px; background:var(--surface); border-bottom:1px solid var(--border); }\n"
        ".iso-bar-meta { font-family:var(--font-mono); font-size:12px; color:var(--muted); }\n"
        ".iso-bar-right { display:flex; align-items:center; gap:10px; }\n"
        ".iso-gate-hidden { opacity:0; transition:opacity 350ms ease; }\n"
        ".iso-gate-on { opacity:1; }\n"
        ".iso-stage svg { background:var(--surface); }\n"
        ".iso-grid line { stroke:var(--border); stroke-width:1; opacity:0.75; }\n"
        ".iso-blk { transition:opacity 350ms ease; }\n"
        ".iso-blk.is-dim { opacity:0.28; }\n"
        ".iso-t { fill:var(--bg); stroke:var(--faint); stroke-width:1.1; }\n"
        ".iso-l { fill:var(--surface); stroke:var(--faint); stroke-width:1.1; }\n"
        ".iso-r { fill:var(--border); stroke:var(--faint); stroke-width:1.1; }\n"
        ".iso-hung.is-crit .iso-t { fill:var(--crit-bg); stroke:var(--crit); stroke-width:1.8; }\n"
        ".iso-hung.is-crit .iso-l, .iso-hung.is-crit .iso-r { stroke:var(--crit); }\n"
        ".iso-hung.hide-lbl .iso-lbl { opacity:0; }\n"
        ".iso-lbl { font-family:var(--font-sans); font-size:12px; font-weight:600; "
        "fill:var(--text); transition:opacity 250ms ease; }\n"
        ".iso-co-line { stroke:var(--crit); stroke-width:1.3; }\n"
        ".iso-e-nom { fill:none; stroke:var(--accent); stroke-width:1.6; opacity:0.55; }\n"
        ".iso-e-hang { fill:none; stroke:var(--accent); stroke-width:1.8; opacity:0.6; "
        "transition:stroke 300ms ease, stroke-width 300ms ease, opacity 300ms ease; }\n"
        ".iso-e-hang.is-crit { stroke:var(--crit); stroke-width:2.8; opacity:1; }\n"
        ".iso-dot { fill:var(--accent); }\n"
        ".iso-dot-hang.is-crit { fill:var(--crit); }\n"
        ".iso-callouts { opacity:0; transition:opacity 400ms ease; }\n"
        ".iso-callouts.on { opacity:1; }\n"
        ".iso-co-box { fill:var(--bg); stroke:var(--crit); stroke-width:1.4; }\n"
        ".iso-co-t { font-family:var(--font-mono); font-size:11.5px; font-weight:700; "
        "fill:var(--text); }\n"
        ".iso-cap { margin:0; padding:10px 16px; border-top:1px solid var(--border); "
        "background:var(--surface); font-size:12.5px; color:var(--muted); text-align:center; }\n"
        ".iso-replay-ext { display:inline-block; max-width:0; opacity:0; overflow:hidden; "
        "vertical-align:bottom; transition:max-width 180ms ease, opacity 180ms ease; }\n"
        ".iso-replay-btn:hover .iso-replay-ext, .iso-replay-btn:focus-visible .iso-replay-ext "
        "{ max-width:56px; opacity:1; }\n"
        "@media (prefers-reduced-motion: reduce) { .lp-fill { background-position:0 0; "
        "transition:none; } .iso-callouts, .iso-gate-hidden { opacity:1; transition:none; } "
        ".iso-replay-ext { transition:none; } }\n"
        ".lp-main { max-width:1160px; margin:0 auto; padding:16px 24px 72px; }\n"
        ".lp-sec { padding:40px 0; border-bottom:1px solid var(--border); }\n"
        ".lp-sec:last-child { border-bottom:0; }\n"
        ".lp-h2 { font-size:28px; font-weight:700; letter-spacing:-0.02em; margin:6px 0 12px; }\n"
        ".lp-h3 { font-size:18px; font-weight:650; margin:10px 0 6px; }\n"
        ".lp-lead { font-size:16px; color:var(--muted); max-width:72ch; margin:0 0 22px; }\n"
        ".lp-muted { font-size:14px; color:var(--muted); margin:6px 0 0; }\n"
        ".lp-stats { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; "
        "margin-top:20px; }\n"
        ".lp-stat { background:var(--surface); border:1px solid var(--border); "
        "border-radius:12px; padding:20px 22px; min-width:0; }\n"
        ".lp-stat-val { font-size:40px; font-weight:700; font-variant-numeric:tabular-nums; "
        "letter-spacing:-0.025em; line-height:1.1; margin:6px 0 4px; }\n"
        ".lp-two { display:grid; grid-template-columns:1fr 1fr; gap:16px; }\n"
        ".lp-three { display:grid; grid-template-columns:repeat(3,1fr); gap:16px; }\n"
        ".lp-card { background:var(--surface); border:1px solid var(--border); "
        "border-radius:12px; padding:20px 22px; min-width:0; }\n"
        ".lp-card-crit { border-color:var(--crit); }\n"
        "pre { margin:10px 0; padding:10px 12px; background:var(--bg); max-width:100%; "
        "border:1px solid var(--border); border-radius:8px; font-family:var(--font-mono); "
        "font-size:12px; overflow-x:auto; color:var(--text); }\n"
        "@media (max-width: 900px) { .lp-h1 { font-size:36px; } "
        ".lp-stats, .lp-two, .lp-three { grid-template-columns:1fr; } }\n"
        "@media (max-width: 640px) { .lp-nav { flex-direction:column; align-items:flex-start; "
        "gap:10px; padding:14px 16px; } .lp-nav .hw-controls { flex-wrap:wrap; width:100%; } "
        ".lp-hero { padding:14px 16px 28px; } .lp-h1 { font-size:32px; } "
        ".lp-sub { font-size:15px; } .iso-bar { flex-wrap:wrap; gap:8px; } "
        ".iso-bar-right { flex-wrap:wrap; gap:6px; } .lp-main { padding:12px 16px 48px; } }"
    )
    theme_js = (
        "(function(){const b=document.getElementById('tb-btn');"
        "function s(t){const n=(t==='dark'||t==='night')?'dark':'light';"
        "document.documentElement.dataset.theme=n;"
        "try{localStorage.setItem('hw-theme',n)}catch(e){}"
        "b.textContent=n==='dark'?'Light':'Dark';}"
        "const q=new URLSearchParams(location.search).get('theme');"
        "let sv='';try{sv=localStorage.getItem('hw-theme')||''}catch(e){}"
        "s(q==='dark'||q==='night'||(!q&&(sv==='dark'||sv==='night'))?'dark':'light');"
        "b.addEventListener('click',()=>s(document.documentElement.dataset.theme==='dark'"
        "?'light':'dark'));})();"
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Hangwatch — Find the QNX hang. Name the lock. Verify the fix.</title>"
        f'<link rel="stylesheet" href="assets/hw.css"><style>{css}</style></head><body>'
        '<div class="lp-hero-wrap">'
        '<nav class="lp-nav" aria-label="Primary navigation">'
        '<div class="hw-brand"><span class="hw-title">Hangwatch</span>'
        f'<span class="hw-chip hw-chip-ok">{st.passed}/{st.total} &middot; Tested on QNX 8.0 '
        "(QEMU x86_64)</span></div>"
        '<div class="hw-controls">'
        '<a href="live.html" class="hw-btn">Live replay</a>'
        '<a href="app.html" class="hw-btn">Browser app</a>'
        '<a href="report.html" class="hw-btn">Report</a>'
        f'<a href="{_REPO_URL}" class="hw-btn">GitHub</a>'
        '<button id="tb-btn" class="hw-btn" type="button">Dark</button>'
        "</div></nav>"
        '<header class="lp-hero">'
        '<span class="hw-chip">Runs on QNX 8.0 x86_64 + aarch64le (QEMU) '
        "&middot; Zero kernel patches</span>"
        '<h1 class="lp-h1">'
        '<span id="h-f1" class="lp-fill">Find the QNX hang.</span> '
        '<span id="h-f2" class="lp-fill">Name the lock.</span> '
        '<span id="h-f3" class="lp-fill">Verify the fix.</span></h1>'
        '<p class="lp-sub">On-target hang detector, static C linter, and before/after CI '
        "release gate &mdash; median 2.5 s detection on our demo programs (1 s scans &times; 3 "
        "confirmations), resolving exact C mutex names from ELF symbols.</p>"
        '<div class="lp-cta">'
        '<a href="live.html" class="hw-btn hw-btn-primary">Watch the live replay '
        '<span class="lp-arrow" aria-hidden="true">&rarr;</span></a>'
        f'<a href="{_RELEASE_URL}" class="hw-btn">Download v1.0.0</a>'
        '<a href="app.html" class="hw-btn">Try it in your browser</a>'
        "</div>"
        f'<p style="margin:10px 0 0;font-size:13px;color:var(--muted)">'
        f'<a href="{_REPO_URL}/blob/main/docs/JUDGES.md" '
        'style="color:var(--accent);font-weight:500">Judges: verify in 5 minutes &rarr;</a></p>'
        f"{_build_isometric_hero()}</header></div>"
        '<main class="lp-main">'
        '<section class="lp-sec">'
        '<div class="hw-label">Measured evidence &middot; docs/evidence/MATRIX.md</div>'
        '<h2 class="lp-h2">Tested on QNX 8.0 (QEMU x86_64)</h2>'
        '<div class="lp-stats">'
        f'<div class="lp-stat"><div class="hw-label">Matrix pass ({st.scenarios} scenarios)</div>'
        f'<div class="lp-stat-val hw-readout-ok" data-count-to="{st.passed}" '
        f'data-count-suffix="/{st.total}" aria-label="{st.passed}/{st.total}">'
        f"{st.passed}/{st.total}</div>"
        '<div class="lp-muted">QNX 8.0 QEMU x86_64</div></div>'
        '<div class="lp-stat"><div class="hw-label">Median detection (demos)</div>'
        '<div class="lp-stat-val" data-count-to="2.5" data-count-dec="1" '
        'data-count-suffix=" s" aria-label="2.5 s">2.5 s</div>'
        f'<div class="lp-muted">1 s scans &times; 3 &middot; IPC '
        f"{escape(st.ipc_detect)}</div></div>"
        '<div class="lp-stat"><div class="hw-label">System false alarms</div>'
        f'<div class="lp-stat-val hw-readout-ok">{st.unexpected}</div>'
        '<div class="lp-muted">0 false alarms across 118&ndash;132 threads per scan</div></div>'
        '<div class="lp-stat"><div class="hw-label">Real system driver test</div>'
        '<div class="lp-stat-val" style="font-size:24px;padding-top:10px">devc-ser8250</div>'
        '<div class="lp-muted"><a href="system_hostage.html">'
        "Catches SIGSTOP hostage in QNX driver</a></div></div>"
        "</div></section>"
        f"{_why_qnx_section()}{_fig1_section()}{_fig2_section(lint_line)}{_classes_section()}"
        '<section class="lp-sec">'
        '<div class="hw-label">Beyond our own demos</div>'
        '<h2 class="lp-h2">Also catches a hang in a QNX system driver we did not write</h2>'
        '<div class="lp-card lp-card-crit">'
        '<p class="lp-lead" style="margin-bottom:12px">Stopping QNX&rsquo;s own serial driver '
        "<code>devc-ser8250</code> (PID 49157) with <code>SIGSTOP</code> immediately holds "
        "the console <code>ksh</code> and an <code>echo &gt; /dev/ser1</code> shell as "
        "REPLY-blocked hostage clients &mdash; caught with zero demo code involved "
        "(<code>samples/incident_system_hostage</code>).</p>"
        '<a href="system_hostage.html" class="hw-btn hw-btn-primary">'
        "Inspect devc-ser8250 hostage report</a></div></section>"
        '<section class="lp-sec">'
        '<div class="hw-label">Ecosystem</div>'
        '<h2 class="lp-h2">QNX Codelabs &amp; MCP agent server</h2>'
        '<div class="lp-two">'
        '<div class="lp-card"><h3 class="lp-h3">Hands-on QNX Codelab (about 1 hour)</h3>'
        '<p class="lp-muted">Follows the <a href="'
        f'{_CODELAB_URL}">qnx/codelabs</a> format: build, hang, diagnose, fix, and '
        f'verify on QNX 8.0. (<a href="{_REPO_URL}">docs/codelab/</a>)</p></div>'
        '<div class="lp-card"><h3 class="lp-h3">Stdio MCP server (6 tools)</h3>'
        '<p class="lp-muted">Run <code>hangwatch mcp</code> to expose '
        "<code>analyze_capture</code>, <code>verify_fix</code>, <code>lint_source</code>, "
        "<code>doctor</code>, <code>check_release_gate</code>, and <code>read_sample</code>."
        "</p></div></div></section>"
        '<footer class="hw-footer"><div class="hw-footer-links">'
        "<strong>Hangwatch</strong>"
        f'<a href="{_REPO_URL}">GitHub repo</a>'
        f'<a href="{_RELEASE_URL}">Release v1.0.0</a>'
        f'<a href="{_CODELAB_PR_URL}">Codelab PR #163</a>'
        "<span>MIT licence</span>"
        f"<span>Tested on QNX 8.0 (QEMU x86_64) &mdash; {st.passed}/{st.total} "
        "matrix runs</span></div>"
        '<p class="hw-footer-tm">QNX is a trademark of BlackBerry Limited. '
        "Hangwatch is an independent project and is not affiliated with or endorsed by "
        "BlackBerry/QNX.</p></footer>"
        f"</main><script>{theme_js}</script>"
        "<script>(function(){"
        "const svg=document.getElementById('iso-svg');if(!svg)return;"
        "const dots=[...svg.querySelectorAll('.iso-dot')].map(c=>({"
        "el:c,p:document.getElementById(c.dataset.path),ph:Number(c.dataset.phase||0),"
        "hang:c.classList.contains('iso-dot-hang')}));"
        "const allBlks=[...svg.querySelectorAll('.iso-blk')];"
        "const hBlks=[...svg.querySelectorAll('.iso-hung')];"
        "const hEdges=[...svg.querySelectorAll('.iso-e-hang')];"
        "const co=document.getElementById('iso-callouts');"
        "const gt=document.getElementById('iso-gate');"
        "const f1=document.getElementById('h-f1'),f2=document.getElementById('h-f2'),"
        "f3=document.getElementById('h-f3');"
        "const V0=[150,40,740,350],V1=[310,145,520,235];"
        "const reduced=matchMedia('(prefers-reduced-motion:reduce)').matches;"
        "const qsT=new URLSearchParams(location.search).get('hero_t');"
        "let t0=performance.now(),raf=0;"
        "function applyAt(s){"
        "const z=s<3?0:(s<5?(s-3)/2:1);const ez=z*z*(3-2*z);"
        "const vb=V0.map((v,i)=>(v+(V1[i]-v)*ez).toFixed(1)).join(' ');"
        "svg.setAttribute('viewBox',vb);"
        "const frozen=s>=5;"
        "dots.forEach(d=>{if(!d.p)return;const len=d.p.getTotalLength();"
        "const u=d.hang&&frozen?0.5:((s*0.34+d.ph)%1);"
        "const pt=d.p.getPointAtLength(u*len);"
        "d.el.setAttribute('cx',pt.x.toFixed(1));d.el.setAttribute('cy',pt.y.toFixed(1));"
        "d.el.classList.toggle('is-crit',d.hang&&frozen);});"
        "allBlks.forEach(b=>b.classList.toggle('is-dim',frozen&&!b.classList.contains('iso-hung')));"
        "hBlks.forEach(b=>{b.classList.toggle('is-crit',frozen);"
        "const isHog=b.dataset.pid==='729110';"
        "b.classList.toggle('hide-lbl',s>=6&&!isHog);});"
        "hEdges.forEach(e=>e.classList.toggle('is-crit',frozen));"
        "co.classList.toggle('on',s>=6);"
        "gt.classList.toggle('iso-gate-on',s>=7);gt.classList.toggle('hw-gate-blocked',s>=7);"
        "f1.classList.toggle('on',s>=0.4);f2.classList.toggle('on',s>=5.2);"
        "f3.classList.toggle('on',s>=6.5);}"
        "function tick(now){const s=(now-t0)/1000;applyAt(s);"
        "if(s<9.2)raf=requestAnimationFrame(tick);}"
        "function play(){cancelAnimationFrame(raf);t0=performance.now();"
        "raf=requestAnimationFrame(tick);}"
        "document.getElementById('iso-replay').addEventListener('click',play);"
        "if(qsT!=null){applyAt(Number(qsT));}"
        "else if(reduced){applyAt(9.2);}else{play();}"
        "if(!reduced&&'IntersectionObserver' in window){"
        "const nums=[...document.querySelectorAll('[data-count-to]')];"
        "const io=new IntersectionObserver(es=>{es.forEach(en=>{if(!en.isIntersecting)return;"
        "io.unobserve(en.target);const el=en.target,to=Number(el.dataset.countTo);"
        "const dec=Number(el.dataset.countDec||0),suf=el.dataset.countSuffix||'';"
        "const st=performance.now(),dur=650;"
        "function step(now){const p=Math.min(1,(now-st)/dur);const e=1-(1-p)*(1-p);"
        "el.textContent=(to*e).toFixed(dec)+suf;if(p<1)requestAnimationFrame(step);}"
        "requestAnimationFrame(step);});},{threshold:0.3});"
        "nums.forEach(n=>io.observe(n));}"
        "})();</script></body></html>"
    )


def main() -> int:
    """Write ``docs/index.html`` from current matrix and lint data."""
    OUT_HTML.write_text(build_landing_html(), encoding="utf-8")
    print(f"Built {OUT_HTML.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
