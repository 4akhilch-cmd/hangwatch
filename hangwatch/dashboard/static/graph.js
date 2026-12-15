/* FIG. 1 — Wait-for & lock ownership engineering drawing (Paper/Night CSS vars). */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const SHORT = {
    MUTEX: "MTX", SEND: "SND", REPLY: "RPL", STOPPED: "STP",
    RUNNING: "RUN", READY: "RDY", RECEIVE: "RCV", NANOSLEEP: "SLP", JOIN: "JIN"
  };

  function el(tag, attrs, text) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, String(v));
    if (text != null) n.textContent = String(text);
    return n;
  }

  function trunc(s, n) {
    return s && s.length > n ? s.slice(0, n - 1) + "…" : (s || "");
  }

  function buildDefs(svg) {
    const defs = el("defs");
    for (const [id, color] of [["hw-arr", "var(--ink)"], ["hw-arr-crit", "var(--orange)"]]) {
      const m = el("marker", {
        id, viewBox: "0 0 10 10", refX: 9, refY: 5,
        markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse"
      });
      m.appendChild(el("path", { d: "M 0 1.5 L 9 5 L 0 8.5 z", fill: color }));
      defs.appendChild(m);
    }
    const pat = el("pattern", {
      id: "hw-hatch", width: 8, height: 8,
      patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"
    });
    pat.appendChild(el("line", { x1: 0, y1: 0, x2: 0, y2: 8, stroke: "var(--ink-30)", "stroke-width": 1.5 }));
    defs.appendChild(pat);
    svg.appendChild(defs);
  }

  function pickNodes(frame) {
    const threads = frame.threads || [];
    const findings = frame.findings || [];
    const cycles = frame.cycles || [];
    const cycKeys = new Set();
    for (const c of cycles) {
      for (const [p, t] of c.members || []) cycKeys.add(p + ":" + t);
    }
    const findPids = new Set();
    for (const f of findings) for (const p of f.pids || []) findPids.add(p);

    const byKey = new Map();
    const list = [];
    const hasCycles = cycKeys.size > 0;
    for (const t of threads) {
      const k = t.pid + ":" + t.tid;
      const inCyc = cycKeys.has(k);
      const activeBlocker =
        inCyc ||
        t.state === "MUTEX" || t.state === "SEND" || t.state === "STOPPED" ||
        (t.state === "READY" && (t.ready_scans || 0) >= 2) ||
        (!hasCycles && findPids.has(t.pid) && t.state === "RUNNING");
      if (activeBlocker && t.proc !== "pidin" && t.proc !== "ksh") {
        if (!byKey.has(k)) {
          const node = { key: k, t, inCyc, ghost: false };
          byKey.set(k, node);
          list.push(node);
        }
      }
    }
    // Add ghost nodes for orphaned mutex owners or missing IPC targets
    for (const n of [...list]) {
      const t = n.t;
      if (t.state === "MUTEX" && t.mutex_owner_tid != null) {
        const ok = t.pid + ":" + t.mutex_owner_tid;
        if (!byKey.has(ok)) {
          const ghost = {
            key: ok, ghost: true, inCyc: false,
            t: { pid: t.pid, tid: t.mutex_owner_tid, proc: t.proc, thread: "tid " + t.mutex_owner_tid + " (exited)", state: "EXITED", prio: 0, policy: "" }
          };
          byKey.set(ok, ghost);
          list.push(ghost);
        }
      }
    }
    return { list: list.slice(0, 6), byKey, cycKeys, findPids };
  }

  function drawNominal(svg, frame) {
    const g = el("g");
    g.appendChild(el("rect", {
      x: 36, y: 40, width: 568, height: 92, rx: 1,
      fill: "var(--green-bg)", stroke: "var(--green)", "stroke-width": 1.5
    }));
    g.appendChild(el("text", {
      x: 320, y: 78, "text-anchor": "middle", fill: "var(--green)",
      "font-family": "var(--font-head)", "font-size": 17, "font-weight": 700, "letter-spacing": "0.08em"
    }, "NO ACTIVE WAIT CYCLES — SYSTEM NOMINAL"));
    g.appendChild(el("text", {
      x: 320, y: 104, "text-anchor": "middle", fill: "var(--ink-60)",
      "font-family": "var(--font-mono)", "font-size": 11
    }, "WATCHING " + (frame.threads || []).length + " THREADS · 0 CRITICAL / 0 HIGH FINDINGS"));

    const sample = (frame.threads || []).filter(t => t.proc !== "pidin").slice(0, 3);
    sample.forEach((t, i) => {
      const x = 36 + i * 194, y = 166;
      g.appendChild(el("rect", { x, y, width: 180, height: 64, rx: 1, fill: "var(--sheet)", stroke: "var(--ink)", "stroke-width": 1 }));
      g.appendChild(el("rect", { x, y, width: 180, height: 18, fill: "var(--paper)", stroke: "var(--ink)", "stroke-width": 1 }));
      g.appendChild(el("text", { x: x + 6, y: y + 13, fill: "var(--green)", "font-family": "var(--font-mono)", "font-size": 10, "font-weight": 700 },
        (SHORT[t.state] || t.state) + " · " + t.prio + (t.policy || "")));
      g.appendChild(el("text", { x: x + 6, y: y + 38, fill: "var(--ink)", "font-family": "var(--font-mono)", "font-size": 11, "font-weight": 700 },
        trunc(t.proc + ":" + t.thread, 22)));
      g.appendChild(el("text", { x: x + 6, y: y + 54, fill: "var(--ink-60)", "font-family": "var(--font-mono)", "font-size": 10 },
        "pid " + t.pid + " : tid " + t.tid));
    });
    svg.appendChild(g);
  }

  function layoutNodes(list) {
    const n = list.length;
    const w = 224, h = 72;
    const pos = new Map();
    if (n === 1) {
      pos.set(list[0].key, { x: 208, y: 88, w, h });
    } else if (n === 2) {
      pos.set(list[0].key, { x: 22, y: 88, w, h });
      pos.set(list[1].key, { x: 394, y: 88, w, h });
    } else if (n === 3) {
      pos.set(list[0].key, { x: 22, y: 26, w, h });
      pos.set(list[1].key, { x: 394, y: 26, w, h });
      pos.set(list[2].key, { x: 208, y: 158, w, h });
    } else {
      list.forEach((item, i) => {
        const col = i % 2, row = Math.floor(i / 2);
        pos.set(item.key, { x: col === 0 ? 22 : 394, y: 16 + row * 82, w, h });
      });
    }
    return pos;
  }

  function drawCallout(svg, mx, my, dx, dy, line1, line2, crit) {
    const ex = mx + dx, ey = my + dy;
    const anchor = dx >= 0 ? "start" : "end";
    const tx = ex + (dx >= 0 ? 5 : -5);
    svg.appendChild(el("circle", { cx: mx, cy: my, r: 2.5, fill: crit ? "var(--orange)" : "var(--ink)" }));
    svg.appendChild(el("polyline", {
      points: mx + "," + my + " " + ex + "," + ey + " " + (ex + (dx >= 0 ? 18 : -18)) + "," + ey,
      fill: "none", stroke: crit ? "var(--orange)" : "var(--ink-60)", "stroke-width": 1
    }));
    svg.appendChild(el("text", {
      x: tx, y: ey - 4, "text-anchor": anchor, fill: "var(--ink)",
      "font-family": "var(--font-mono)", "font-size": 11, "font-weight": 700
    }, line1));
    if (line2) {
      svg.appendChild(el("text", {
        x: tx, y: ey + 10, "text-anchor": anchor, fill: "var(--ink-60)",
        "font-family": "var(--font-mono)", "font-size": 9.5
      }, line2));
    }
  }

  function drawEdges(svg, list, byKey, pos, frame, animate) {
    let markerPlaced = false;
    const findings = frame.findings || [];
    const hasHog = findings.some(f => f.rule_id === "cpu_hog" || f.rule_id === "starvation");

    for (const node of list) {
      const t = node.t;
      let targetKey = null, label1 = "", label2 = "";
      if (t.state === "MUTEX" && t.mutex_owner_tid != null) {
        targetKey = t.pid + ":" + t.mutex_owner_tid;
        label1 = t.mutex_name || "mutex";
        label2 = "owner tid " + t.mutex_owner_tid + (label1.includes("+0x") ? " (map offset)" : " (ELF symbol)");
      } else if ((t.state === "SEND" || t.state === "REPLY") && t.blocked_int != null) {
        for (const cand of list) {
          if (cand.t.pid === t.blocked_int && cand.key !== node.key) { targetKey = cand.key; break; }
        }
        label1 = "MsgSend -> pid " + t.blocked_int;
        label2 = "IPC " + t.state + (t.blocked_ms ? " · " + (t.blocked_ms / 1000).toFixed(1) + "s" : "");
      }
      if (!targetKey || !pos.has(targetKey)) continue;
      const a = pos.get(node.key), b = pos.get(targetKey);
      const crit = node.inCyc || (byKey.get(targetKey) && byKey.get(targetKey).ghost);
      const dir = b.x >= a.x ? 1 : -1;
      const yOff = dir > 0 ? -14 : 14;
      const x1 = dir > 0 ? a.x + a.w : a.x;
      const x2 = dir > 0 ? b.x : b.x + b.w;
      const y1 = a.y + a.h / 2 + (dir > 0 ? -16 : 16);
      const y2 = b.y + b.h / 2 + (dir > 0 ? -16 : 16);
      const mx = (x1 + x2) / 2, cy = (y1 + y2) / 2 + (dir > 0 ? -42 : 42);
      const path = el("path", {
        d: "M " + x1 + " " + y1 + " Q " + mx + " " + cy + " " + x2 + " " + y2,
        fill: "none", stroke: crit ? "var(--orange)" : "var(--ink)",
        "stroke-width": crit ? 2.2 : 1.3,
        "marker-end": crit ? "url(#hw-arr-crit)" : "url(#hw-arr)"
      });
      if (crit && animate) path.setAttribute("class", "hw-cycle-draw");
      svg.appendChild(path);
      drawCallout(svg, mx, (y1 + cy) / 2, dir > 0 ? 8 : -8, dir > 0 ? -24 : 26, label1, label2, crit);
      if (crit && !markerPlaced) {
        markerPlaced = true;
        const cx = (a.x + a.w / 2 + b.x + b.w / 2) / 2;
        const my = (a.y + a.h / 2 + b.y + b.h / 2) / 2;
        svg.appendChild(el("circle", { cx, cy: my, r: 10, fill: "var(--orange)" }));
        svg.appendChild(el("text", {
          x: cx, y: my + 4, "text-anchor": "middle", fill: "#FFFFFF",
          "font-family": "var(--font-mono)", "font-size": 11, "font-weight": 700
        }, "1"));
      }
    }

    if (hasHog && !markerPlaced) {
      const hog = list.find(n => n.t.state === "RUNNING" && n.t.prio >= 50);
      const starved = list.find(n => n.t.state === "READY" && (n.t.ready_scans || 0) >= 2);
      if (hog && starved && pos.has(hog.key) && pos.has(starved.key)) {
        const a = pos.get(hog.key), b = pos.get(starved.key);
        const x1 = a.x + a.w / 2, y1 = a.y + a.h;
        const x2 = b.x + b.w / 2, y2 = b.y;
        svg.appendChild(el("line", {
          x1, y1, x2, y2, stroke: "var(--orange)", "stroke-width": 2,
          "stroke-dasharray": "5 3", "marker-end": "url(#hw-arr-crit)"
        }));
        drawCallout(svg, (x1 + x2) / 2, (y1 + y2) / 2, 16, -6,
          "PREEMPTS (" + hog.t.prio + hog.t.policy + " > " + starved.t.prio + starved.t.policy + ")",
          "starved " + starved.t.ready_scans + " scans", true);
      }
    }
  }

  function render(container, frame, onSelect, opts) {
    container.innerHTML = "";
    const svg = el("svg", {
      viewBox: "0 0 640 248", width: "100%", role: "img",
      "aria-label": "FIG. 1 Wait-for and lock ownership graph"
    });
    buildDefs(svg);
    const { list, byKey, findPids } = pickNodes(frame);
    if (!list.length || ((frame.findings || []).length === 0 && (frame.cycles || []).length === 0)) {
      drawNominal(svg, frame);
      container.appendChild(svg);
      return;
    }
    const pos = layoutNodes(list);
    drawEdges(svg, list, byKey, pos, frame, Boolean(opts && opts.animateCycle));

    for (const node of list) {
      const box = pos.get(node.key);
      const t = node.t;
      const crit = node.inCyc || findPids.has(t.pid) && (t.state === "MUTEX" || t.state === "SEND" || t.state === "STOPPED" || (t.state === "RUNNING" && t.prio >= 50) || (t.ready_scans || 0) >= 2);
      const g = el("g", { style: "cursor:pointer" });
      g.addEventListener("click", () => {
        const f = (frame.findings || []).find(x => (x.pids || []).includes(t.pid)) || (frame.findings || [])[0];
        if (f && onSelect) onSelect(f);
      });
      const fill = t.state === "STOPPED" ? "url(#hw-hatch)" : "var(--sheet)";
      const rect = el("rect", {
        x: box.x, y: box.y, width: box.w, height: box.h, rx: 1,
        fill, stroke: crit ? "var(--orange)" : "var(--ink)",
        "stroke-width": crit ? 2 : 1.2
      });
      if (node.ghost) rect.setAttribute("stroke-dasharray", "5 3");
      g.appendChild(rect);

      // Header strip inside node
      g.appendChild(el("rect", {
        x: box.x, y: box.y, width: box.w, height: 18,
        fill: crit ? "var(--orange-bg)" : "var(--paper)",
        stroke: crit ? "var(--orange)" : "var(--ink)", "stroke-width": 1
      }));
      const code = node.ghost ? "EXITED" : (SHORT[t.state] || t.state);
      g.appendChild(el("text", {
        x: box.x + 6, y: box.y + 13, fill: crit ? "var(--orange)" : "var(--ink)",
        "font-family": "var(--font-mono)", "font-size": 10, "font-weight": 700
      }, code + (node.ghost ? " · ORPHAN OWNER" : " · PRIO " + t.prio + (t.policy || ""))));

      g.appendChild(el("text", {
        x: box.x + 7, y: box.y + 38, fill: "var(--ink)",
        "font-family": "var(--font-mono)", "font-size": 11, "font-weight": 700
      }, trunc(t.proc + ":" + t.thread, 29)));

      const sub = node.ghost
        ? "pid " + t.pid + " : tid " + t.tid + " (gone)"
        : "pid " + t.pid + " : tid " + t.tid + (t.blocked_ms >= 500 ? " · " + (t.blocked_ms / 1000).toFixed(1) + "s" : "");
      g.appendChild(el("text", {
        x: box.x + 7, y: box.y + 55, fill: "var(--ink-60)",
        "font-family": "var(--font-mono)", "font-size": 9.5
      }, sub));
      svg.appendChild(g);
    }
    container.appendChild(svg);
  }

  window.HWGraph = { render };
})();
