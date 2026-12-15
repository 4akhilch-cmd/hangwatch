/* Fig. 2 — Logic-analyzer thread timeline (Visual Identity v2, clipped labels, no flapping). */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const LEFT = 216, RIGHT = 1104, TOP = 46, LANE_H = 30;

  function el(tag, attrs, text) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, String(v));
    if (text != null) n.textContent = String(text);
    return n;
  }

  function trunc(s, n) {
    return s && s.length > n ? s.slice(0, n - 1) + "…" : (s || "");
  }

  function collectLanes(frames) {
    const order = [], seen = new Map();
    const skip = new Set(["pidin", "ksh", "procnto-smp-instr", "io-sock", "slogger2", "pipe", "sh", "sshd-session", "sshd", "devc-ser8250"]);
    for (const f of frames) {
      for (const t of f.threads || []) {
        if (skip.has(t.proc)) continue;
        if (t.thread === "hw_resmgr" || t.thread === "mutex_main" || t.thread === "hog_main") continue;
        const key = t.pid + ":" + t.tid;
        if (!seen.has(key)) {
          const item = { key, pid: t.pid, tid: t.tid, proc: t.proc, thread: t.thread };
          seen.set(key, item);
          order.push(item);
        }
      }
    }
    return order.slice(0, 7);
  }

  function findEvents(frames) {
    const evs = [];
    let prev = "PASS", num = 0;
    const NAMES = { mutex_deadlock: "Mutex deadlock", deadlock: "IPC deadlock", starvation: "Starvation", cpu_hog: "CPU hog" };
    for (const f of frames) {
      const st = (f.gate && f.gate.status) || "PASS";
      const rule = (f.findings && f.findings[0] && f.findings[0].rule_id) || "";
      if (st !== prev || (st === "BLOCKED" && evs.length && evs[evs.length - 1].rule !== rule)) {
        if (st === "BLOCKED") {
          num += 1;
          evs.push({ t: f.t, kind: "BLOCKED", num, rule, label: "(" + num + ") " + (NAMES[rule] || rule) });
        } else if (prev === "BLOCKED") {
          evs.push({ t: f.t, kind: "PASS", num: 0, rule: "", label: "Pass" });
        }
      }
      prev = st;
    }
    return evs;
  }

  function isStuck(t, frame) {
    const pids = new Set();
    for (const f of frame.findings || []) for (const p of f.pids || []) pids.add(p);
    if (!pids.has(t.pid)) return false;
    if (t.state === "MUTEX" || t.state === "SEND" || t.state === "STOPPED") return true;
    if (t.state === "RUNNING" && t.prio >= 50) return true;
    if (t.state === "READY" && (t.ready_scans || 0) >= 2) return true;
    return false;
  }

  function drawWaveform(svg, lane, y, frames, xOf) {
    svg.appendChild(el("rect", { x: LEFT, y: y + 3, width: RIGHT - LEFT, height: LANE_H - 6, rx: 4, fill: "var(--surface)" }));
    svg.appendChild(el("line", { x1: 0, y1: y + LANE_H, x2: RIGHT, y2: y + LANE_H, stroke: "var(--border)", "stroke-width": 1 }));
    svg.appendChild(el("text", {
      x: 6, y: y + 14, fill: "var(--text)", "font-family": "var(--font-sans)", "font-size": 12.5, "font-weight": 600
    }, trunc(lane.thread, 22)));
    svg.appendChild(el("text", {
      x: 6, y: y + 26, fill: "var(--muted)", "font-family": "var(--font-mono)", "font-size": 10
    }, trunc(lane.proc + " · " + lane.pid + ":" + lane.tid, 28)));

    // Group contiguous stuck segments so each segment's width is measured cleanly
    const segments = [];
    let curSeg = null;
    for (let i = 0; i < frames.length; i++) {
      const f = frames[i];
      const nextT = i + 1 < frames.length ? frames[i + 1].t : f.t + 1;
      const x1 = xOf(f.t), x2 = Math.max(x1 + 2, xOf(nextT));
      const t = (f.threads || []).find(th => th.pid === lane.pid && th.tid === lane.tid);
      if (!t) {
        curSeg = null;
        continue;
      }
      if (isStuck(t, f)) {
        if (!curSeg) { curSeg = { startT: f.t, endT: nextT, stopped: t.state === "STOPPED" }; segments.push(curSeg); }
        else curSeg.endT = nextT;
      } else {
        curSeg = null;
        const isRun = t.state === "RUNNING";
        const isWait = t.state === "READY" || t.state === "MUTEX" || t.state === "SEND" || t.state === "REPLY";
        const lvl = isRun ? y + 7 : (isWait ? y + 15 : y + 22);
        const col = isRun ? "var(--ok)" : (isWait ? "var(--warn)" : "var(--faint)");
        svg.appendChild(el("line", { x1, y1: lvl, x2, y2: lvl, stroke: col, "stroke-width": isRun ? 2.5 : 1.6 }));
      }
    }

    for (const seg of segments) {
      const sx = xOf(seg.startT), ex = xOf(seg.endT);
      const segW = Math.max(3, ex - sx);
      svg.appendChild(el("rect", {
        x: sx, y: y + 6, width: segW, height: 18, rx: 4,
        fill: seg.stopped ? "var(--stopped)" : "var(--crit)"
      }));
      const label = "Stuck " + (seg.endT - seg.startT).toFixed(1) + " s";
      const textW = label.length * 6.8 + 14;
      if (segW >= textW) {
        svg.appendChild(el("text", {
          x: sx + 7, y: y + 18.5, fill: "#FFFFFF",
          "font-family": "var(--font-mono)", "font-size": 10.5, "font-weight": 600
        }, label));
      }
    }
  }

  function render(container, frames, curIdx, cursors, onCursor) {
    container.innerHTML = "";
    if (!frames.length) return;
    const lanes = collectLanes(frames);
    const maxT = Math.max(10, frames[frames.length - 1].t + 1);
    const xOf = t => LEFT + (Math.max(0, Math.min(maxT, t)) / maxT) * (RIGHT - LEFT);
    const tOf = x => Math.max(0, Math.min(maxT, ((x - LEFT) / (RIGHT - LEFT)) * maxT));
    const totalH = TOP + Math.max(1, lanes.length) * LANE_H + 10;

    const svg = el("svg", {
      viewBox: "0 0 1120 " + totalH, width: "100%", role: "img",
      "aria-label": "Fig. 2 Logic-analyzer thread timeline"
    });

    svg.appendChild(el("line", { x1: LEFT, y1: TOP, x2: RIGHT, y2: TOP, stroke: "var(--border)", "stroke-width": 1.2 }));
    const step = maxT > 20 ? 10 : 2;
    for (let s = 0; s <= maxT; s += 1) {
      const x = xOf(s);
      const major = s % step === 0;
      svg.appendChild(el("line", {
        x1: x, y1: major ? TOP - 6 : TOP - 3, x2: x, y2: TOP,
        stroke: major ? "var(--muted)" : "var(--border)", "stroke-width": 1
      }));
      if (major) {
        svg.appendChild(el("line", { x1: x, y1: TOP, x2: x, y2: totalH, stroke: "var(--border)", "stroke-width": 1, opacity: 0.6 }));
        svg.appendChild(el("text", {
          x: x + 3, y: TOP - 9, fill: "var(--muted)",
          "font-family": "var(--font-mono)", "font-size": 10
        }, s + "s"));
      }
    }

    // Event flags (de-collided with >= 105px spacing)
    let lastFlagX = -999;
    for (const ev of findEvents(frames)) {
      const x = xOf(ev.t);
      const col = ev.kind === "BLOCKED" ? "var(--crit)" : "var(--ok)";
      const bg = ev.kind === "BLOCKED" ? "var(--crit-bg)" : "var(--ok-bg)";
      svg.appendChild(el("line", { x1: x, y1: 24, x2: x, y2: totalH, stroke: col, "stroke-width": 1.2, "stroke-dasharray": "3 3" }));
      if (ev.label && x - lastFlagX >= 105) {
        const fw = ev.label.length * 6.5 + 14;
        const fx = Math.min(x, RIGHT - fw);
        svg.appendChild(el("rect", { x: fx, y: 6, width: fw, height: 18, rx: 9, fill: bg, stroke: col, "stroke-width": 1 }));
        svg.appendChild(el("text", {
          x: fx + 7, y: 18.5, fill: col,
          "font-family": "var(--font-sans)", "font-size": 10.5, "font-weight": 600
        }, ev.label));
        lastFlagX = fx + fw;
      }
    }

    lanes.forEach((lane, i) => drawWaveform(svg, lane, TOP + i * LANE_H, frames, xOf));

    // Playhead
    const curT = frames[Math.min(curIdx, frames.length - 1)].t;
    const px = xOf(curT);
    svg.appendChild(el("line", { x1: px, y1: TOP, x2: px, y2: totalH, stroke: "var(--accent)", "stroke-width": 2 }));

    // A / B Cursors (indigo)
    if (cursors && cursors.a != null) {
      const xa = xOf(cursors.a);
      svg.appendChild(el("line", { x1: xa, y1: 24, x2: xa, y2: totalH, stroke: "var(--accent)", "stroke-width": 1.5, "stroke-dasharray": "4 2" }));
      svg.appendChild(el("text", { x: xa + 4, y: totalH - 4, fill: "var(--accent)", "font-family": "var(--font-mono)", "font-size": 10.5, "font-weight": 600 }, "A=" + cursors.a.toFixed(1) + "s"));
    }
    if (cursors && cursors.b != null) {
      const xb = xOf(cursors.b);
      svg.appendChild(el("line", { x1: xb, y1: 24, x2: xb, y2: totalH, stroke: "var(--accent)", "stroke-width": 1.5, "stroke-dasharray": "4 2" }));
      svg.appendChild(el("text", { x: xb + 4, y: totalH - 4, fill: "var(--accent)", "font-family": "var(--font-mono)", "font-size": 10.5, "font-weight": 600 }, "B=" + cursors.b.toFixed(1) + "s"));
    }
    if (cursors && cursors.a != null && cursors.b != null) {
      const x1 = xOf(Math.min(cursors.a, cursors.b)), x2 = xOf(Math.max(cursors.a, cursors.b));
      const dt = Math.abs(cursors.b - cursors.a).toFixed(2);
      svg.appendChild(el("line", { x1, y1: 32, x2, y2: 32, stroke: "var(--accent)", "stroke-width": 1.5 }));
      svg.appendChild(el("text", {
        x: (x1 + x2) / 2, y: 29, "text-anchor": "middle", fill: "var(--accent)",
        "font-family": "var(--font-mono)", "font-size": 10.5, "font-weight": 700
      }, "Δt = " + dt + " s"));
    }

    svg.style.cursor = "crosshair";
    svg.addEventListener("click", ev => {
      const rect = svg.getBoundingClientRect();
      const sx = ((ev.clientX - rect.left) / rect.width) * 1120;
      if (sx < LEFT || sx > RIGHT) return;
      if (onCursor) onCursor(ev.shiftKey ? "b" : "a", tOf(sx));
    });
    container.appendChild(svg);
  }

  function renderCompare(container, bugFrames, fixedFrames) {
    container.innerHTML = "";
    const wrap = document.createElement("div");
    wrap.className = "compare-grid";
    const mk = (title, pillText, pillCls, frames) => {
      const box = document.createElement("div");
      box.style.border = "1px solid var(--border)";
      box.style.borderRadius = "10px";
      box.style.padding = "12px";
      const hd = document.createElement("div");
      hd.className = "hw-fig-head";
      hd.innerHTML = '<span class="hw-fig-title">' + title + '</span><span class="hw-gate ' + pillCls + '">' + pillText + "</span>";
      const body = document.createElement("div");
      box.appendChild(hd);
      box.appendChild(body);
      render(body, frames, frames.length - 1, {}, null);
      return box;
    };
    wrap.appendChild(mk("Before — Bug build (samples/incident_bugs)", "Release gate: Blocked", "hw-gate-blocked", bugFrames));
    wrap.appendChild(mk("After — Fixed build (samples/incident_fixed)", "Release gate: Pass", "", fixedFrames));
    container.appendChild(wrap);
  }

  window.HWTimeline = { render, renderCompare };
})();
