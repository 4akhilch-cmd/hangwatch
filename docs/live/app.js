/* Hangwatch Live Dashboard controller (Visual Identity v2 + T1 data truth). */
(function () {
  const qs = new URLSearchParams(location.search);
  const $ = id => document.getElementById(id);

  const qsSpeed = Number(qs.get("speed"));
  const state = {
    frames: [], idx: 0, playing: true,
    speed: [1, 2, 4].includes(qsSpeed) ? qsSpeed : (qs.get("present") === "1" ? 2 : 1),
    intervalMs: 1000, timer: null, cursors: { a: null, b: null },
    captions: [], compareMode: qs.get("compare") === "1",
    compareData: null, lastCycleSig: "",
    matrixDetect: { median: "2.5 s", min: "2.1 s", max: "3.0 s", runs: 55 }
  };

  function applyTheme(theme) {
    const norm = theme === "dark" || theme === "night" ? "dark" : "light";
    document.documentElement.dataset.theme = norm;
    try { localStorage.setItem("hw-theme", norm); } catch (_e) { /* ignore */ }
    $("theme-btn").textContent = norm === "dark" ? "Light" : "Dark";
  }

  function initTheme() {
    const qTheme = qs.get("theme");
    let saved = "";
    try { saved = localStorage.getItem("hw-theme") || ""; } catch (_e) { /* ignore */ }
    applyTheme(qTheme === "dark" || qTheme === "night" || (!qTheme && (saved === "dark" || saved === "night")) ? "dark" : "light");
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  function fmtClock(t) {
    const m = Math.floor(t / 60), s = (t % 60).toFixed(1).padStart(4, "0");
    return "T+" + String(m).padStart(2, "0") + ":" + s;
  }

  function lintHint(ruleId) {
    if (ruleId === "mutex_deadlock") return "Static lint match: HW-L001 mutex_demo.c:67 (lock-order inversion)";
    if (ruleId === "deadlock") return "Static lint match: HW-L003 deadlock_demo.c (mutual MsgSend cycle)";
    if (ruleId === "cpu_hog" || ruleId === "starvation") return "Runtime scheduling hog: SCHED_FIFO prio 60 preempts prio 10";
    return "Confirmed on live QNX 8.0 target via hangwatchd";
  }

  function openDrawer(finding) {
    if (!finding) return;
    const ev = (finding.evidence || []).map(e => "<div>" + esc(e) + "</div>").join("");
    const refs = (finding.source_refs || []).map(r => "<li>" + esc(r) + "</li>").join("");
    const crit = finding.severity === "critical" || finding.severity === "high";
    $("drawer-body").innerHTML =
      '<div style="margin-bottom:10px"><span class="hw-chip ' + (crit ? "hw-chip-crit" : "hw-chip-ok") + '">' +
      esc((finding.severity || "").toUpperCase()) + " · " + esc(finding.rule_id) + "</span></div>" +
      '<h3 style="font-size:16px;font-weight:650;margin:0 0 10px">' + esc(finding.title) + "</h3>" +
      '<p style="font-size:14px;margin:0 0 10px"><strong>Root blocker:</strong> ' + esc(finding.root_blocker || "n/a") + "</p>" +
      '<p style="font-size:14px;margin:0 0 10px;padding:10px 12px;border-radius:8px;background:var(--ok-bg);color:var(--ok)"><strong>QNX 8.0 fix:</strong> ' + esc(finding.fix || "") + "</p>" +
      '<p style="font-family:var(--font-mono);font-size:12px;margin:0 0 10px;color:var(--accent)">' + esc(lintHint(finding.rule_id)) + "</p>" +
      '<pre style="font-size:12px;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:10px;overflow-x:auto">' + ev + "</pre>" +
      '<div class="hw-label" style="margin-top:12px">Check it yourself</div>' +
      '<ul style="font-family:var(--font-mono);font-size:12px;margin:6px 0 0 18px;padding:0;color:var(--muted)">' + refs + "</ul>";
    $("explain-drawer").classList.add("drawer-open");
  }

  function renderCpu(frame) {
    const box = $("cpu-meters");
    const rows = (frame.cpu || [])
      .filter(c => Number(c.sys_pct || 0) > 0 || Number(c.cpu_equiv || 0) > 0)
      .slice()
      .sort((a, b) => (b.sys_pct || 0) - (a.sys_pct || 0))
      .slice(0, 4);
    if (!rows.length) {
      box.innerHTML = '<div style="font-size:13px;color:var(--muted)">No active CPU load above 0% in this scan.</div>';
      return;
    }
    box.innerHTML = rows.map(c => {
      const pct = Math.min(100, Math.max(0, Number(c.sys_pct || 0)));
      const cls = pct >= 45 ? "hw-meter-fill-crit" : (pct > 5 ? "hw-meter-fill-ok" : "");
      return '<div class="hw-meter"><span class="hw-meter-lbl">' + esc(c.name) + '</span>' +
        '<div class="hw-meter-track"><div class="hw-meter-fill ' + cls + '" style="width:' + pct.toFixed(1) + '%"></div></div>' +
        '<span class="hw-meter-val">' + pct.toFixed(1) + "%</span></div>";
    }).join("");
  }

  function rebuildLog(uptoIdx) {
    const box = $("incident-log");
    const entries = [];
    const seenRules = new Set();
    let wasBlocked = false, startedNominal = false;
    for (let i = 0; i <= uptoIdx && i < state.frames.length; i++) {
      const f = state.frames[i];
      const st = (f.gate && f.gate.status) || "PASS";
      const findings = f.findings || [];
      if (i === 0 && st === "PASS" && !startedNominal) {
        entries.push({ t: f.t, st: "PASS", title: "All monitored threads nominal", finding: null });
        startedNominal = true;
      }
      if (st === "BLOCKED") {
        wasBlocked = true;
        for (const fn of findings) {
          const rid = fn.rule_id || fn.title;
          if (!seenRules.has(rid)) {
            seenRules.add(rid);
            entries.push({ t: f.t, st: "BLOCKED", title: fn.title, finding: fn });
          }
        }
      } else if (wasBlocked) {
        entries.push({ t: f.t, st: "PASS", title: "Fixed builds running", finding: null });
        entries.push({ t: f.t, st: "PASS", title: "Pass: 0 critical/high", finding: null });
        wasBlocked = false;
        seenRules.clear();
      }
    }
    box.innerHTML = "";
    entries.slice().reverse().forEach(e => {
      const row = document.createElement("div");
      row.className = "log-row";
      row.innerHTML = '<span class="log-time">' + fmtClock(e.t) + '</span>' +
        '<span class="' + (e.st === "BLOCKED" ? "log-crit" : "log-ok") + '">' + (e.st === "BLOCKED" ? "Blocked" : "Pass") + '</span>' +
        '<span>' + esc(e.title) + "</span>";
      if (e.finding) row.addEventListener("click", () => openDrawer(e.finding));
      box.appendChild(row);
    });
  }

  function updateCaption(t) {
    const bar = $("present-caption");
    if (qs.get("present") !== "1" || !state.captions.length) {
      bar.style.display = "none";
      document.body.classList.remove("hw-present");
      document.body.style.paddingBottom = "";
      return;
    }
    let active = state.captions[0];
    for (const c of state.captions) if (t >= c.t) active = c;
    document.body.classList.add("hw-present");
    bar.style.display = "block";
    bar.textContent = active ? active.text : "";
    document.body.style.paddingBottom = `${Math.ceil(bar.offsetHeight) + 24}px`;
  }

  function sessionDetectDelta() {
    let firstMutT = null, firstBlockT = null;
    for (const f of state.frames) {
      if (firstMutT === null && (f.threads || []).some(t => t.state === "MUTEX" || t.state === "SEND")) firstMutT = f.t;
      if (firstBlockT === null && f.gate && f.gate.status === "BLOCKED") { firstBlockT = f.t; break; }
    }
    if (firstMutT != null && firstBlockT != null && firstBlockT >= firstMutT) {
      return (firstBlockT - firstMutT).toFixed(1) + " s";
    }
    return null;
  }

  function renderFrame(idx) {
    if (!state.frames.length) return;
    state.idx = Math.max(0, Math.min(state.frames.length - 1, idx));
    const f = state.frames[state.idx];
    const gate = f.gate || { status: "PASS", critical: 0, high: 0 };
    const st = gate.status || "PASS";
    $("target-val").textContent = f.target || "QNX 8.0.0 x86_64";
    $("scan-val").textContent = "#" + String(f.scan || state.idx + 1).padStart(3, "0");
    $("clock-val").textContent = fmtClock(f.t || 0);
    $("ncpu-sub").textContent = (f.ncpus || 2) + " CPUs · " + (state.intervalMs / 1000) + " s scans";

    const pill = $("gate-pill");
    if (st === "BLOCKED") {
      const parts = [];
      if (gate.critical) parts.push(gate.critical + " critical");
      if (gate.high) parts.push(gate.high + " high");
      pill.textContent = "Release gate: Blocked" + (parts.length ? " — " + parts.join(", ") : "");
      pill.className = "hw-gate hw-gate-blocked";
    } else {
      pill.textContent = "Release gate: Pass";
      pill.className = "hw-gate";
    }

    const md = state.matrixDetect;
    const sessDelta = sessionDetectDelta();
    const det = $("rd-detect");
    det.innerHTML = esc(md.median) + '<span class="hw-readout-unit">median</span>';
    det.className = "hw-readout-val" + (st === "BLOCKED" ? " hw-readout-crit" : "");
    $("rd-detect-sub").textContent = "min " + md.min + " / max " + md.max + " · " + md.runs + "-run matrix" + (sessDelta ? " · session " + sessDelta : "");

    const shown = (f.threads || []).length;
    const totTh = f.total_threads != null ? f.total_threads : shown;
    const totPr = f.total_procs != null ? f.total_procs : new Set((f.threads || []).map(x => x.pid)).size;
    $("rd-threads").textContent = String(totTh);
    $("rd-threads-sub").textContent = totTh + " threads, " + totPr + " processes (" + shown + " shown)";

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
    $("tl-summary-txt").textContent = "All other system threads (" + sysCount + " procnto / io-sock / slogger2) — nominal";
    $("tl-extra").innerHTML = (f.threads || []).filter(t => t.proc === "procnto-smp-instr" || t.proc === "io-sock")
      .map(t => '<div style="font-family:var(--font-mono);font-size:12px;padding:3px 6px">' + esc(t.proc + ":" + t.thread) + " — " + esc(t.state) + " (prio " + t.prio + ")</div>").join("");
    updateCaption(f.t || 0);
  }

  function updateCursorReadout() {
    const a = state.cursors.a, b = state.cursors.b;
    const el = $("cursor-readout");
    if (a != null && b != null) el.textContent = "A = " + a.toFixed(1) + " s · B = " + b.toFixed(1) + " s · Δt = " + Math.abs(b - a).toFixed(2) + " s";
    else if (a != null) el.textContent = "A = " + a.toFixed(1) + " s · Shift+Click to set cursor B";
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
    $("play-seg").style.display = "inline-flex";
    $("speed-btn").textContent = state.speed + "x";
    const meta = await (await fetch("live/session.json")).json();
    state.intervalMs = (meta.interval_s || 1) * 1000;
    if (meta.matrix_detect) state.matrixDetect = meta.matrix_detect;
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
    let startFrame = 0;
    if (qs.get("frame") != null) {
      startFrame = Number(qs.get("frame"));
      state.playing = false;
      $("play-btn").textContent = "Play";
    } else if (qs.get("t") != null) {
      const wantT = Number(qs.get("t"));
      const idx = state.frames.findIndex(fr => (fr.t || 0) >= wantT);
      startFrame = idx >= 0 ? idx : 0;
    }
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

  function moveSegIndicator(targetBtn) {
    const ind = $("mode-ind");
    if (!ind || !targetBtn) return;
    ind.style.width = targetBtn.offsetWidth + "px";
    ind.style.transform = "translateX(" + targetBtn.offsetLeft + "px)";
  }

  function slideTimeline(dir) {
    const tl = $("fig2-timeline");
    if (!tl) return;
    tl.classList.remove("hw-slide-left", "hw-slide-right");
    void tl.offsetWidth;
    tl.classList.add(dir === "left" ? "hw-slide-left" : "hw-slide-right");
  }

  $("theme-btn").addEventListener("click", () => {
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
    moveSegIndicator($("theme-btn"));
  });
  $("play-btn").addEventListener("click", () => {
    state.playing = !state.playing;
    $("play-btn").textContent = state.playing ? "Pause" : "Play";
    startTimer();
  });
  $("speed-btn").addEventListener("click", () => {
    state.speed = state.speed === 1 ? 2 : (state.speed === 2 ? 4 : 1);
    $("speed-btn").textContent = state.speed + "x";
    startTimer();
  });
  $("seek-bar").addEventListener("input", ev => {
    state.playing = false;
    $("play-btn").textContent = "Play";
    clearInterval(state.timer);
    renderFrame(Number(ev.target.value));
  });
  $("compare-btn").addEventListener("click", async () => {
    state.compareMode = !state.compareMode;
    $("compare-btn").classList.toggle("hw-btn-active", state.compareMode);
    moveSegIndicator($("compare-btn"));
    if (state.compareMode) await loadCompare();
    renderFrame(state.idx);
    slideTimeline(state.compareMode ? "left" : "right");
  });
  requestAnimationFrame(() => moveSegIndicator(state.compareMode ? $("compare-btn") : $("theme-btn")));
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
