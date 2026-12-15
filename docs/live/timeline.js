/* FIG. 2 — Saleae-style logic-analyzer thread timeline with interactive A/B cursors. */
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
    const skip = new Set(["pidin", "ksh", "procnto-smp-instr", "io-sock", "slogger2", "pipe", "sh"]);
    for (const f of frames) {
      for (const t of f.threads || []) {
        if (skip.has(t.proc)) continue;
        if (t.thread === "hw_resmgr" || t.thread === "mutex_main" || t.thread === "hog_main") continue;
        const key = t.pid + ":" + t.tid;
        if (!seen.has(key)) {
          const item = { key, pid: t.pid, tid: t.tid, label: t.proc + ":" + t.thread };
          seen.set(key, item);
          order.push(item);
        }
      }
    }
    return order.slice(0, 7);
  }

  function findEvents(frames) {
    const evs = [];
    let prev = "PASS", num = 0, lastLabelT = -99;
    const SHORT_RULE = { mutex_deadlock: "MUTEX", deadlock: "IPC", starvation: "STARV", cpu_hog: "HOG" };
    for (const f of frames) {
      const st = (f.gate && f.gate.status) || "PASS";
      const rule = (f.findings && f.findings[0] && f.findings[0].rule_id) || "";
      if (st !== prev || (st === "BLOCKED" && evs.length && evs[evs.length - 1].rule !== rule)) {
        const showLabel = (f.t - lastLabelT) >= 6.0;
        if (st === "BLOCKED") {
          num += 1;
          const tag = SHORT_RULE[rule] || rule.toUpperCase();
          evs.push({ t: f.t, kind: "BLOCKED", num, rule, label: showLabel ? "(" + num + ") " + tag : "(" + num + ")" });
          if (showLabel) lastLabelT = f.t;
        } else if (prev === "BLOCKED") {
          evs.push({ t: f.t, kind: "PASS", num: 0, rule: "", label: showLabel ? "PASS" : "" });
          if (showLabel) lastLabelT = f.t;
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
    svg.appendChild(el("line", { x1: 0, y1: y + LANE_H, x2: RIGHT, y2: y + LANE_H, stroke: "var(--rule)", "stroke-width": 1 }));
    svg.appendChild(el("text", {
      x: 6, y: y + 14, fill: "var(--ink)", "font-family": "var(--font-mono)", "font-size": 10.5, "font-weight": 700
    }, trunc(lane.label, 25)));
    svg.appendChild(el("text", {
      x: 6, y: y + 25, fill: "var(--ink-60)", "font-family": "var(--font-mono)", "font-size": 9
    }, "pid " + lane.pid + " : tid " + lane.tid));

    let stuckStart = null, stuckEnd = null;
    for (let i = 0; i < frames.length; i++) {
      const f = frames[i];
      const nextT = i + 1 < frames.length ? frames[i + 1].t : f.t + 1;
      const x1 = xOf(f.t), x2 = Math.max(x1 + 2, xOf(nextT));
      const t = (f.threads || []).find(th => th.pid === lane.pid && th.tid === lane.tid);
      if (!t) {
        svg.appendChild(el("line", { x1, y1: y + 22, x2, y2: y + 22, stroke: "var(--rule)", "stroke-dasharray": "2 3" }));
        continue;
      }
      const stuck = isStuck(t, f);
      if (stuck) {
        if (stuckStart === null) stuckStart = f.t;
        stuckEnd = nextT;
        svg.appendChild(el("rect", {
          x: x1, y: y + 6, width: x2 - x1, height: 18,
          fill: "var(--orange)", opacity: 0.92
        }));
      } else {
        const lvl = t.state === "RUNNING" ? y + 6 : (t.state === "READY" ? y + 14 : y + 22);
        const col = t.state === "RUNNING" ? "var(--green)" : "var(--ink-60)";
        svg.appendChild(el("line", { x1, y1: lvl, x2, y2: lvl, stroke: col, "stroke-width": t.state === "RUNNING" ? 2.2 : 1.5 }));
      }
    }
    if (stuckStart !== null && stuckEnd !== null) {
      const dur = (stuckEnd - stuckStart).toFixed(1) + "s";
      const sx = xOf(stuckStart), ex = xOf(stuckEnd);
      if (ex - sx > 44) {
        svg.appendChild(el("text", {
          x: sx + 4, y: y + 18, fill: "#FFFFFF",
          "font-family": "var(--font-mono)", "font-size": 9.5, "font-weight": 700
        }, "STUCK " + dur));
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
      "aria-label": "FIG. 2 Logic-analyzer thread timeline"
    });

    // Time axis + gridlines
    svg.appendChild(el("line", { x1: LEFT, y1: TOP, x2: RIGHT, y2: TOP, stroke: "var(--ink)", "stroke-width": 1 }));
    svg.appendChild(el("line", { x1: LEFT, y1: 14, x2: LEFT, y2: totalH, stroke: "var(--ink)", "stroke-width": 1 }));
    const step = maxT > 20 ? 10 : 2;
    for (let s = 0; s <= maxT; s += 1) {
      const x = xOf(s);
      const major = s % step === 0;
      svg.appendChild(el("line", {
        x1: x, y1: major ? TOP - 7 : TOP - 3, x2: x, y2: TOP,
        stroke: major ? "var(--ink)" : "var(--ink-60)", "stroke-width": 1
      }));
      if (major) {
        svg.appendChild(el("line", { x1: x, y1: TOP, x2: x, y2: totalH, stroke: "var(--rule)", "stroke-width": 1 }));
        svg.appendChild(el("text", {
          x: x + 2, y: TOP - 9, fill: "var(--ink-60)",
          "font-family": "var(--font-mono)", "font-size": 9.5
        }, s + "s"));
      }
    }

    // Event markers (spaced cleanly so labels never collide)
    let lastLabelX = -999;
    for (const ev of findEvents(frames)) {
      const x = xOf(ev.t);
      const col = ev.kind === "BLOCKED" ? "var(--orange)" : "var(--green)";
      svg.appendChild(el("line", { x1: x, y1: 24, x2: x, y2: totalH, stroke: col, "stroke-width": 1, "stroke-dasharray": "3 3" }));
      if (ev.label && x - lastLabelX >= 68) {
        svg.appendChild(el("text", {
          x: Math.min(x + 3, RIGHT - 70), y: 20, fill: col,
          "font-family": "var(--font-mono)", "font-size": 9.5, "font-weight": 700
        }, ev.label));
        lastLabelX = x;
      }
    }

    // Lanes
    lanes.forEach((lane, i) => drawWaveform(svg, lane, TOP + i * LANE_H, frames, xOf));

    // Playhead
    const curT = frames[Math.min(curIdx, frames.length - 1)].t;
    const px = xOf(curT);
    svg.appendChild(el("line", { x1: px, y1: TOP, x2: px, y2: totalH, stroke: "var(--ink)", "stroke-width": 1.6 }));

    // A / B Cursors + dimension arrow
    if (cursors && cursors.a != null) {
      const xa = xOf(cursors.a);
      svg.appendChild(el("line", { x1: xa, y1: 24, x2: xa, y2: totalH, stroke: "var(--orange)", "stroke-width": 1.4, "stroke-dasharray": "4 2" }));
      svg.appendChild(el("text", { x: xa + 3, y: totalH - 3, fill: "var(--orange)", "font-family": "var(--font-mono)", "font-size": 10, "font-weight": 700 }, "A=" + cursors.a.toFixed(1) + "s"));
    }
    if (cursors && cursors.b != null) {
      const xb = xOf(cursors.b);
      svg.appendChild(el("line", { x1: xb, y1: 24, x2: xb, y2: totalH, stroke: "var(--green)", "stroke-width": 1.4, "stroke-dasharray": "4 2" }));
      svg.appendChild(el("text", { x: xb + 3, y: totalH - 3, fill: "var(--green)", "font-family": "var(--font-mono)", "font-size": 10, "font-weight": 700 }, "B=" + cursors.b.toFixed(1) + "s"));
    }
    if (cursors && cursors.a != null && cursors.b != null) {
      const x1 = xOf(Math.min(cursors.a, cursors.b)), x2 = xOf(Math.max(cursors.a, cursors.b));
      const dt = Math.abs(cursors.b - cursors.a).toFixed(2);
      svg.appendChild(el("line", { x1, y1: 31, x2, y2: 31, stroke: "var(--ink)", "stroke-width": 1.2 }));
      svg.appendChild(el("text", {
        x: (x1 + x2) / 2, y: 28, "text-anchor": "middle", fill: "var(--ink)",
        "font-family": "var(--font-mono)", "font-size": 10, "font-weight": 700
      }, "|<- Δt = " + dt + " s ->|"));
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
    const mk = (title, stampText, stampCls, frames) => {
      const box = document.createElement("div");
      box.style.border = "1px solid var(--rule)";
      box.style.padding = "6px";
      const hd = document.createElement("div");
      hd.className = "hw-fig-head";
      hd.innerHTML = '<span class="hw-fig-title">' + title + '</span><span class="hw-stamp ' + stampCls + '">' + stampText + "</span>";
      const body = document.createElement("div");
      box.appendChild(hd);
      box.appendChild(body);
      render(body, frames, frames.length - 1, {}, null);
      return box;
    };
    wrap.appendChild(mk("BEFORE — BUG BUILD (samples/incident_bugs)", "BLOCKED", "hw-stamp-blocked", bugFrames));
    wrap.appendChild(mk("AFTER — FIXED BUILD (samples/incident_fixed)", "PASS · FIXED", "hw-stamp-pass", fixedFrames));
    container.appendChild(wrap);
  }

  window.HWTimeline = { render, renderCompare };
})();
