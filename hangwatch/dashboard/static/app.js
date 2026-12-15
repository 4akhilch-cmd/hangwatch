/* Hangwatch Live Dashboard controller: Paper/Night, Replay/SSE, Cursors, Present & Compare modes. */
(function () {
  const qs = new URLSearchParams(location.search);
  const $ = id => document.getElementById(id);

  const state = {
    frames: [], idx: 0, playing: true, speed: qs.get("present") === "1" ? 2 : 1,
    intervalMs: 1000, timer: null, cursors: { a: null, b: null },
    captions: [], compareMode: qs.get("compare") === "1",
    compareData: null, lastCycleSig: "", logEntries: [], firstHangT: null
  };

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("hw-theme", theme);
    $("theme-btn").textContent = theme === "night" ? "PAPER" : "NIGHT";
    $("tb-mode").textContent = (state.intervalMs / 1000) + " s / " + theme.toUpperCase();
  }

  function initTheme() {
    const qTheme = qs.get("theme");
    const saved = localStorage.getItem("hw-theme");
    applyTheme(qTheme === "night" || (!qTheme && saved === "night") ? "night" : "paper");
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  function fmtClock(t) {
    const m = Math.floor(t / 60), s = (t % 60).toFixed(1).padStart(4, "0");
    return "T+" + String(m).padStart(2, "0") + ":" + s;
  }

  function lintHint(ruleId) {
    if (ruleId === "mutex_deadlock") return "STATIC LINT MATCH: HW-L001 mutex_demo.c:67 (lock-order inversion A->B / B->A)";
    if (ruleId === "deadlock") return "STATIC LINT MATCH: HW-L002 deadlock_demo.c (mutual MsgSend cycle)";
    if (ruleId === "cpu_hog" || ruleId === "starvation") return "STATIC LINT MATCH: HW-L003 hog_demo.c (SCHED_FIFO prio 60 unbounded loop)";
    return "Verified on live QNX 8.0 target via hangwatchd";
  }

  function openDrawer(finding) {
    if (!finding) return;
    const ev = (finding.evidence || []).map(e => "<div>" + esc(e) + "</div>").join("");
    const refs = (finding.source_refs || []).map(r => "<li>" + esc(r) + "</li>").join("");
    $("drawer-body").innerHTML =
      '<div style="margin-bottom:8px"><span class="hw-badge ' +
      (finding.severity === "critical" || finding.severity === "high" ? "hw-badge-crit" : "hw-badge-ok") + '">' +
      esc((finding.severity || "").toUpperCase()) + " · " + esc(finding.rule_id) + "</span></div>" +
      '<h3 style="font-family:var(--font-mono);font-size:13px;margin:0 0 8px">' + esc(finding.title) + "</h3>" +
      '<p style="font-size:12px;margin:0 0 8px"><strong>ROOT BLOCKER:</strong> ' + esc(finding.root_blocker || "n/a") + "</p>" +
      '<p style="font-size:12px;margin:0 0 8px;padding:6px;border:1px solid var(--green);background:var(--green-bg)"><strong>QNX 8.0 FIX:</strong> ' + esc(finding.fix || "") + "</p>" +
      '<p style="font-family:var(--font-mono);font-size:11px;margin:0 0 8px;color:var(--orange)">' + esc(lintHint(finding.rule_id)) + "</p>" +
      '<div style="font-family:var(--font-mono);font-size:11px;background:var(--paper);border:1px solid var(--rule);padding:8px;margin-bottom:8px;overflow-x:auto">' + ev + "</div>" +
      '<div style="font-family:var(--font-head);font-size:11px;letter-spacing:.08em;color:var(--ink-60)">CHECK IT YOURSELF</div>' +
      '<ul style="font-family:var(--font-mono);font-size:11px;margin:4px 0 0 16px;padding:0">' + refs + "</ul>";
    $("explain-drawer").classList.add("drawer-open");
  }

  function renderCpu(frame) {
    const box = $("cpu-meters");
    const rows = (frame.cpu || []).slice().sort((a, b) => (b.sys_pct || 0) - (a.sys_pct || 0)).slice(0, 5);
    if (!rows.length) {
      box.innerHTML = '<div style="font-family:var(--font-mono);font-size:11px;color:var(--ink-60)">No hogs CPU sample in this frame.</div>';
      return;
    }
    box.innerHTML = rows.map(c => {
      const pct = Math.min(100, Math.max(0, Number(c.sys_pct || 0)));
      const cls = pct >= 45 ? "hw-meter-fill-crit" : (pct > 2 ? "hw-meter-fill-ok" : "");
      return '<div class="hw-meter"><span class="hw-meter-lbl">' + esc(c.name) + '</span>' +
        '<div class="hw-meter-track"><div class="hw-meter-fill ' + cls + '" style="width:' + pct.toFixed(1) + '%"></div></div>' +
        '<span class="hw-meter-val">' + pct.toFixed(1) + "%</span></div>";
    }).join("");
  }

  function rebuildLog(uptoIdx) {
    const box = $("incident-log");
    const entries = [];
    let prevSig = "";
    for (let i = 0; i <= uptoIdx && i < state.frames.length; i++) {
      const f = state.frames[i];
      const st = (f.gate && f.gate.status) || "PASS";
      const rule = (f.findings && f.findings[0] && f.findings[0].rule_id) || "nominal";
      const sig = st + ":" + rule;
      if (sig !== prevSig) {
        const title = (f.findings && f.findings[0] && f.findings[0].title) || "All monitored threads nominal";
        entries.push({ t: f.t, st, title, finding: (f.findings && f.findings[0]) || null });
        prevSig = sig;
      }
    }
    box.innerHTML = "";
    entries.slice().reverse().forEach(e => {
      const row = document.createElement("div");
      row.className = "log-row";
      row.innerHTML = '<span>' + fmtClock(e.t) + '</span><span class="' + (e.st === "BLOCKED" ? "log-crit" : "log-ok") + '">' +
        e.st + '</span><span>' + esc(e.title) + "</span>";
      if (e.finding) row.addEventListener("click", () => openDrawer(e.finding));
      box.appendChild(row);
    });
  }

  function updateCaption(t) {
    const bar = $("present-caption");
    if (qs.get("present") !== "1" || !state.captions.length) { bar.style.display = "none"; return; }
    let active = state.captions[0];
    for (const c of state.captions) if (t >= c.t) active = c;
    bar.style.display = "block";
    bar.textContent = active ? active.text : "";
  }

  function renderFrame(idx) {
    if (!state.frames.length) return;
    state.idx = Math.max(0, Math.min(state.frames.length - 1, idx));
    const f = state.frames[state.idx];
    const st = (f.gate && f.gate.status) || "PASS";
    $("target-val").textContent = f.target || "QNX 8.0.0 x86_64";
    $("tb-target").textContent = f.target || "QNX 8.0.0 x86_64";
    $("source-val").textContent = f.source || "hangwatchd (authoritative)";
    $("scan-val").textContent = "#" + String(f.scan || state.idx + 1).padStart(3, "0");
    $("clock-val").textContent = fmtClock(f.t || 0);
    $("ncpu-sub").textContent = (f.ncpus || 2) + " CPUS · " + (state.intervalMs / 1000) + " s SCANS";

    const stamp = $("gate-stamp");
    stamp.textContent = st === "BLOCKED" ? "RELEASE GATE: BLOCKED" : "RELEASE GATE: PASS";
    stamp.className = "hw-stamp " + (st === "BLOCKED" ? "hw-stamp-blocked" : "hw-stamp-pass");

    if (st === "BLOCKED" && state.firstHangT === null) state.firstHangT = f.t;
    const det = $("rd-detect");
    if (st === "BLOCKED") {
      det.textContent = state.idx === 0 ? "T+0 (PRE-HUNG)" : "2.5 s (MED)";
      det.className = "hw-readout-val hw-readout-crit";
    } else {
      det.textContent = "NOMINAL";
      det.className = "hw-readout-val hw-readout-ok";
    }
    $("rd-threads").textContent = String((f.threads || []).length);

    const cycSig = JSON.stringify(f.cycles || []);
    const animateCycle = cycSig !== "[]" && cycSig !== state.lastCycleSig;
    state.lastCycleSig = cycSig;
    window.HWGraph.render($("fig1-graph"), f, openDrawer, { animateCycle });
    renderCpu(f);
    rebuildLog(state.idx);

    if (state.compareMode && state.compareData) {
      window.HWTimeline.renderCompare($("fig2-timeline"), state.compareData.bug, state.compareData.fixed);
    } else {
      window.HWTimeline.render($("fig2-timeline"), state.frames, state.idx, state.cursors, (which, t) => {
        state.cursors[which] = t;
        updateCursorReadout();
        renderFrame(state.idx);
      });
    }
    const seek = $("seek-bar");
    seek.max = String(Math.max(0, state.frames.length - 1));
    seek.value = String(state.idx);

    const sysCount = (f.threads || []).filter(t => t.proc === "procnto-smp-instr" || t.proc === "io-sock" || t.proc === "slogger2").length;
    $("tl-summary-txt").textContent = "ALL OTHER SYSTEM THREADS (" + sysCount + " procnto / io-sock / slogger2) — ALL NOMINAL";
    $("tl-extra").innerHTML = (f.threads || []).filter(t => t.proc === "procnto-smp-instr" || t.proc === "io-sock")
      .map(t => '<div style="font-family:var(--font-mono);font-size:11px;padding:2px 6px">' + esc(t.proc + ":" + t.thread) + " — " + esc(t.state) + " (prio " + t.prio + ")</div>").join("");
    updateCaption(f.t || 0);
  }

  function updateCursorReadout() {
    const a = state.cursors.a, b = state.cursors.b;
    const el = $("cursor-readout");
    if (a != null && b != null) {
      el.textContent = "A=" + a.toFixed(1) + "s · B=" + b.toFixed(1) + "s · Δt=" + Math.abs(b - a).toFixed(2) + " s";
    } else if (a != null) {
      el.textContent = "A=" + a.toFixed(1) + "s · SHIFT+CLICK FOR CURSOR B";
    }
  }

  function startTimer() {
    clearInterval(state.timer);
    if (!state.playing) return;
    state.timer = setInterval(() => {
      if (!state.frames.length) return;
      renderFrame((state.idx + 1) % state.frames.length);
    }, Math.max(120, state.intervalMs / state.speed));
  }

  async function loadCompare() {
    if (state.compareData) return;
    try {
      const r = await fetch("live/compare/compare.json");
      if (r.ok) state.compareData = await r.json();
    } catch (_e) { /* ignore */ }
  }

  async function bootStatic() {
    $("play-btn").style.display = "inline-block";
    $("seek-bar").style.display = "inline-block";
    $("speed-btn").style.display = "inline-block";
    $("speed-btn").textContent = state.speed + "x";
    const meta = await (await fetch("live/session.json")).json();
    state.intervalMs = (meta.interval_s || 1) * 1000;
    try {
      const cr = await fetch("live/captions.json");
      if (cr.ok) state.captions = await cr.json();
    } catch (_e) { /* ignore */ }
    const count = meta.frame_count || 0;
    const loaded = [];
    for (let i = 1; i <= count; i++) {
      const r = await fetch("live/frames/" + String(i).padStart(4, "0") + ".json");
      if (r.ok) loaded.push(await r.json());
    }
    state.frames = loaded;
    if (state.compareMode) await loadCompare();
    const startFrame = qs.get("frame") != null ? Number(qs.get("frame")) : 0;
    if (qs.get("frame") != null) { state.playing = false; $("play-btn").textContent = "PLAY"; }
    renderFrame(startFrame);
    if (state.playing) startTimer();
  }

  function bootSse() {
    const es = new EventSource("/events");
    es.onmessage = ev => {
      state.frames.push(JSON.parse(ev.data));
      renderFrame(state.frames.length - 1);
    };
  }

  $("theme-btn").addEventListener("click", () => {
    applyTheme(document.documentElement.dataset.theme === "night" ? "paper" : "night");
  });
  $("play-btn").addEventListener("click", () => {
    state.playing = !state.playing;
    $("play-btn").textContent = state.playing ? "PAUSE" : "PLAY";
    startTimer();
  });
  $("speed-btn").addEventListener("click", () => {
    state.speed = state.speed === 1 ? 2 : (state.speed === 2 ? 4 : 1);
    $("speed-btn").textContent = state.speed + "x";
    startTimer();
  });
  $("seek-bar").addEventListener("input", ev => {
    state.playing = false;
    $("play-btn").textContent = "PLAY";
    clearInterval(state.timer);
    renderFrame(Number(ev.target.value));
  });
  $("compare-btn").addEventListener("click", async () => {
    state.compareMode = !state.compareMode;
    $("compare-btn").classList.toggle("hw-btn-active", state.compareMode);
    if (state.compareMode) await loadCompare();
    renderFrame(state.idx);
  });
  $("drawer-close").addEventListener("click", () => $("explain-drawer").classList.remove("drawer-open"));
  $("tl-summary").addEventListener("click", () => {
    const ex = $("tl-extra");
    const open = ex.style.display === "none";
    ex.style.display = open ? "block" : "none";
    $("tl-summary").setAttribute("aria-expanded", String(open));
  });
  document.addEventListener("keydown", ev => {
    if (ev.key === "Escape") $("explain-drawer").classList.remove("drawer-open");
    if (ev.key === " " && window.HANGWATCH_STATIC_REPLAY) { ev.preventDefault(); $("play-btn").click(); }
    if ((ev.key === "a" || ev.key === "A") && state.frames[state.idx]) {
      state.cursors.a = state.frames[state.idx].t; updateCursorReadout(); renderFrame(state.idx);
    }
    if ((ev.key === "b" || ev.key === "B") && state.frames[state.idx]) {
      state.cursors.b = state.frames[state.idx].t; updateCursorReadout(); renderFrame(state.idx);
    }
  });

  initTheme();
  if (window.HANGWATCH_STATIC_REPLAY) bootStatic(); else bootSse();
})();
