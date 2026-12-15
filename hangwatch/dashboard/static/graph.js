/* Fig. 1 — Wait-for & lock ownership graph (Visual Identity v2: neutral + indigo + semantic). */
(function () {
  const NS = "http://www.w3.org/2000/svg";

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
    for (const [id, color] of [["hw-arr", "var(--muted)"], ["hw-arr-crit", "var(--crit)"]]) {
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
    pat.appendChild(el("line", { x1: 0, y1: 0, x2: 0, y2: 8, stroke: "var(--stopped)", "stroke-width": 1.2, opacity: 0.35 }));
    defs.appendChild(pat);
    svg.appendChild(defs);
  }

  function pickNodes(frame) {
    const threads = frame.threads || [];
    const findings = frame.findings || [];
    const cycles = frame.cycles || [];
    const cycKeys = new Set();
    for (const c of cycles) for (const [p, t] of c.members || []) cycKeys.add(p + ":" + t);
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
        (t.state === "RUNNING" && t.prio >= 50 && t.proc !== "procnto-smp-instr");
      if (activeBlocker && t.proc !== "pidin" && t.proc !== "ksh") {
        if (!byKey.has(k)) {
          const node = { key: k, t, inCyc, ghost: false };
          byKey.set(k, node);
          list.push(node);
        }
      }
    }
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
      x: 32, y: 26, width: 576, height: 74, rx: 10,
      fill: "var(--ok-bg)", stroke: "var(--ok)", "stroke-width": 1.2
    }));
    g.appendChild(el("text", {
      x: 320, y: 58, "text-anchor": "middle", fill: "var(--ok)",
      "font-family": "var(--font-sans)", "font-size": 16, "font-weight": 650
    }, "No active wait cycles — system nominal"));
    g.appendChild(el("text", {
      x: 320, y: 80, "text-anchor": "middle", fill: "var(--muted)",
      "font-family": "var(--font-sans)", "font-size": 12.5
    }, "0 critical / 0 high findings across monitored QNX 8.0 threads"));

    const sample = (frame.threads || []).filter(t => t.proc !== "pidin").slice(0, 3);
    sample.forEach((t, i) => {
      const x = 32 + i * 196, y = 122;
      g.appendChild(el("rect", { x, y, width: 184, height: 74, rx: 10, fill: "var(--bg)", stroke: "var(--border)", "stroke-width": 1.2 }));
      g.appendChild(el("text", { x: x + 12, y: y + 25, fill: "var(--text)", "font-family": "var(--font-sans)", "font-size": 13.5, "font-weight": 600 },
        trunc(t.thread || t.proc, 18)));
      g.appendChild(el("text", { x: x + 12, y: y + 44, fill: "var(--muted)", "font-family": "var(--font-mono)", "font-size": 11 },
        t.pid + ":" + t.tid + " · " + t.prio + (t.policy || "")));
      g.appendChild(el("circle", { cx: x + 16, cy: y + 60, r: 3.5, fill: "var(--ok)" }));
      g.appendChild(el("text", { x: x + 25, y: y + 64, fill: "var(--ok)", "font-family": "var(--font-sans)", "font-size": 11.5, "font-weight": 600 },
        t.state === "RUNNING" ? "Running" : "Nominal"));
    });
    svg.appendChild(g);
  }

  function layoutNodes(list) {
    const n = list.length;
    const w = 196, h = 78;
    const pos = new Map();
    if (n === 1) {
      pos.set(list[0].key, { x: 222, y: 84, w, h });
    } else if (n === 2) {
      pos.set(list[0].key, { x: 12, y: 84, w, h });
      pos.set(list[1].key, { x: 432, y: 84, w, h });
    } else if (n === 3) {
      pos.set(list[0].key, { x: 12, y: 24, w, h });
      pos.set(list[1].key, { x: 432, y: 24, w, h });
      pos.set(list[2].key, { x: 222, y: 158, w, h });
    } else {
      list.forEach((item, i) => {
        const col = i % 2, row = Math.floor(i / 2);
        pos.set(item.key, { x: col === 0 ? 12 : 432, y: 28 + row * 128, w, h });
      });
    }
    return pos;
  }

  function drawCallout(svg, mx, my, dy, primary, secondary, crit) {
    const ey = my + dy;
    const bw = Math.min(208, Math.max(primary.length * 8.4, (secondary || "").length * 5.8) + 16);
    const bh = secondary ? 32 : 20;
    svg.appendChild(el("rect", {
      x: mx - bw / 2, y: ey - 13, width: bw, height: bh, rx: 6,
      fill: "var(--bg)", stroke: crit ? "var(--crit)" : "var(--border)", "stroke-width": 1
    }));
    svg.appendChild(el("text", {
      x: mx, y: ey, "text-anchor": "middle", fill: "var(--text)",
      "font-family": "var(--font-mono)", "font-size": 13.5, "font-weight": 700
    }, primary));
    if (secondary) {
      svg.appendChild(el("text", {
        x: mx, y: ey + 13, "text-anchor": "middle", fill: "var(--muted)",
        "font-family": "var(--font-mono)", "font-size": 9.5
      }, secondary));
    }
  }

  function drawEdges(svg, list, byKey, pos, frame, animate) {
    let markerPlaced = false;
    const findings = frame.findings || [];
    const hasHog = findings.some(f => f.rule_id === "cpu_hog" || f.rule_id === "starvation");

    for (const node of list) {
      const t = node.t;
      let targetKey = null, primary = "", secondary = "";
      if (t.state === "MUTEX" && t.mutex_owner_tid != null) {
        targetKey = t.pid + ":" + t.mutex_owner_tid;
        const sym = t.mutex_symbol || (t.mutex_name && !t.mutex_name.includes("+0x") ? t.mutex_name : "");
        const raw = t.mutex_raw || t.mutex_name || "";
        primary = sym || raw || "mutex";
        secondary = sym
          ? "owner tid " + t.mutex_owner_tid + (raw ? " · " + raw : "")
          : "owner tid " + t.mutex_owner_tid + " · no symbols";
      } else if ((t.state === "SEND" || t.state === "REPLY") && t.blocked_int != null) {
        for (const cand of list) {
          if (cand.t.pid === t.blocked_int && cand.key !== node.key) { targetKey = cand.key; break; }
        }
        primary = "MsgSend -> pid " + t.blocked_int;
        secondary = "IPC " + t.state + (t.blocked_ms ? " · " + (t.blocked_ms / 1000).toFixed(1) + " s" : "");
      }
      if (!targetKey || !pos.has(targetKey)) continue;
      const a = pos.get(node.key), b = pos.get(targetKey);
      const crit = node.inCyc || (byKey.get(targetKey) && byKey.get(targetKey).ghost);
      const dir = b.x >= a.x ? 1 : -1;
      const x1 = dir > 0 ? a.x + a.w : a.x;
      const x2 = dir > 0 ? b.x : b.x + b.w;
      const y1 = a.y + a.h / 2 + (dir > 0 ? -14 : 14);
      const y2 = b.y + b.h / 2 + (dir > 0 ? -14 : 14);
      const mx = (x1 + x2) / 2, cy = (y1 + y2) / 2 + (dir > 0 ? -26 : 26);
      const path = el("path", {
        d: "M " + x1 + " " + y1 + " Q " + mx + " " + cy + " " + x2 + " " + y2,
        fill: "none", stroke: crit ? "var(--crit)" : "var(--muted)",
        "stroke-width": crit ? 2.5 : 2,
        "marker-end": crit ? "url(#hw-arr-crit)" : "url(#hw-arr)"
      });
      if (crit && animate) path.setAttribute("class", "hw-cycle-draw");
      svg.appendChild(path);
      drawCallout(svg, mx, (y1 + cy) / 2, dir > 0 ? -16 : 16, primary, secondary, crit);
      if (crit && !markerPlaced) {
        markerPlaced = true;
        const cx = (a.x + a.w / 2 + b.x + b.w / 2) / 2;
        const my = (a.y + a.h / 2 + b.y + b.h / 2) / 2;
        svg.appendChild(el("circle", { cx, cy: my, r: 11, fill: "var(--crit)" }));
        svg.appendChild(el("text", {
          x: cx, y: my + 4, "text-anchor": "middle", fill: "#FFFFFF",
          "font-family": "var(--font-sans)", "font-size": 12, "font-weight": 700
        }, "1"));
      }
    }

    const hog = list.find(n => n.t.state === "RUNNING" && n.t.prio >= 50);
    const starved = list.find(n => n.t.state === "READY" && (n.t.ready_scans || 0) >= 2);
    if ((hasHog || (hog && starved)) && hog && starved && pos.has(hog.key) && pos.has(starved.key)) {
      const a = pos.get(hog.key), b = pos.get(starved.key);
      const horiz = Math.abs(a.y - b.y) < 20;
      const x1 = horiz ? (a.x < b.x ? a.x + a.w : a.x) : a.x + a.w / 2;
      const y1 = horiz ? a.y + a.h / 2 : a.y + a.h;
      const x2 = horiz ? (a.x < b.x ? b.x : b.x + b.w) : b.x + b.w / 2;
      const y2 = horiz ? b.y + b.h / 2 : b.y;
      svg.appendChild(el("line", {
        x1, y1, x2, y2, stroke: "var(--crit)", "stroke-width": 2.4,
        "stroke-dasharray": "6 4", "marker-end": "url(#hw-arr-crit)"
      }));
      drawCallout(svg, (x1 + x2) / 2, (y1 + y2) / 2, horiz ? -20 : 0,
        "preempts (prio " + hog.t.prio + " > " + starved.t.prio + ")",
        "starved " + starved.t.ready_scans + " scans", true);
    }
  }

  function chipMeta(t, crit, ghost) {
    if (ghost) return { text: "Exited owner", col: "var(--crit)", bg: "var(--crit-bg)" };
    if (t.state === "STOPPED") return { text: "Stopped", col: "var(--stopped)", bg: "var(--stopped-bg)" };
    if (crit) return { text: "Hang · " + t.state, col: "var(--crit)", bg: "var(--crit-bg)" };
    if (t.state === "RUNNING") return { text: "Running", col: "var(--ok)", bg: "var(--ok-bg)" };
    return { text: "Waiting · " + t.state, col: "var(--warn)", bg: "var(--warn-bg)" };
  }

  function render(container, frame, onSelect, opts) {
    container.innerHTML = "";
    const { list, byKey, findPids } = pickNodes(frame);
    const rows = Math.ceil(list.length / 2);
    const totalH = rows >= 3 ? 388 : (rows === 2 ? 286 : 244);
    const svg = el("svg", {
      viewBox: "0 0 640 " + totalH, width: "100%", role: "img",
      "aria-label": "Fig. 1 Wait-for and lock ownership graph"
    });
    buildDefs(svg);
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
      const crit = node.inCyc || (findPids.has(t.pid) && (t.state === "MUTEX" || t.state === "SEND" || t.state === "STOPPED" || (t.state === "RUNNING" && t.prio >= 50) || (t.ready_scans || 0) >= 2));
      const g = el("g", { style: "cursor:pointer" });
      g.addEventListener("click", () => {
        const f = (frame.findings || []).find(x => (x.pids || []).includes(t.pid)) || (frame.findings || [])[0];
        if (f && onSelect) onSelect(f);
      });
      const fill = t.state === "STOPPED" ? "url(#hw-hatch)" : "var(--bg)";
      const rect = el("rect", {
        x: box.x, y: box.y, width: box.w, height: box.h, rx: 10,
        fill, stroke: crit ? "var(--crit)" : "var(--border)",
        "stroke-width": crit ? 2 : 1.4
      });
      if (node.ghost) rect.setAttribute("stroke-dasharray", "6 4");
      g.appendChild(rect);

      g.appendChild(el("title", null,
        (t.proc || "") + ":" + (t.thread || "") + " (" + t.pid + ":" + t.tid + ") " +
        t.prio + (t.policy || "") + " " + t.state));

      // Thread name (sans 14.5px semibold)
      g.appendChild(el("text", {
        x: box.x + 12, y: box.y + 25, fill: "var(--text)",
        "font-family": "var(--font-sans)", "font-size": 14.5, "font-weight": 600
      }, trunc(t.thread || t.proc, 19)));

      // pid:tid (mono 10.5px muted, safely clipped inside 196px box)
      const sub = node.ghost
        ? t.proc + " · " + t.pid + ":" + t.tid
        : t.proc + " · " + t.pid + ":" + t.tid + " · " + t.prio + (t.policy || "");
      g.appendChild(el("text", {
        x: box.x + 12, y: box.y + 43, fill: "var(--muted)",
        "font-family": "var(--font-mono)", "font-size": 10.5
      }, trunc(sub, 24)));

      // State chip pill
      const chip = chipMeta(t, crit, node.ghost);
      const chipW = Math.min(box.w - 28, chip.text.length * 7 + 26);
      g.appendChild(el("rect", {
        x: box.x + 14, y: box.y + 54, width: chipW, height: 20, rx: 10, fill: chip.bg
      }));
      g.appendChild(el("circle", { cx: box.x + 24, cy: box.y + 64, r: 3.5, fill: chip.col }));
      g.appendChild(el("text", {
        x: box.x + 33, y: box.y + 68, fill: chip.col,
        "font-family": "var(--font-sans)", "font-size": 11.5, "font-weight": 600
      }, chip.text));
      svg.appendChild(g);
    }
    container.appendChild(svg);
  }

  window.HWGraph = { render };
})();
