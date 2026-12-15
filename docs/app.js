let pyodide = null;
let manifest = {};

function setStatus(msg) {
  document.getElementById("status").textContent = msg;
}

function setIframeHtml(html) {
  document.getElementById("report-frame").srcdoc = html;
}

async function fetchSampleFiles(name) {
  const files = manifest[name] || [];
  const entries = {};
  for (const fname of files) {
    const res = await fetch(`app/samples/${name}/${fname}`);
    if (!res.ok) continue;
    if (fname.startsWith("bin/")) {
      entries[fname] = new Uint8Array(await res.arrayBuffer());
    } else {
      entries[fname] = await res.text();
    }
  }
  return entries;
}

async function writeVirtualFolder(folder, filesObj) {
  pyodide.globals.set("_hw_dir", folder);
  pyodide.globals.set("_hw_files", pyodide.toPy(filesObj));
  await pyodide.runPythonAsync(`
import shutil
from pathlib import Path
p = Path(_hw_dir)
if p.exists():
    shutil.rmtree(p)
p.mkdir(parents=True, exist_ok=True)
for k, v in _hw_files.items():
    dest = p / k
    dest.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(v, str):
        dest.write_text(v, encoding="utf-8")
    else:
        dest.write_bytes(bytes(v))
`);
}

async function runAnalyzeFiles(label, filesObj) {
  setStatus(`Running Hangwatch on ${label}...`);
  const t0 = performance.now();
  await writeVirtualFolder(`/tmp/hw/${label}`, filesObj);
  pyodide.globals.set("_hw_label", label);
  const html = await pyodide.runPythonAsync(`
from pathlib import Path
from hangwatch.collect import load_snapshot
from hangwatch.explain import explain_findings
from hangwatch.model import ReportOptions, RuleConfig
from hangwatch.report.html import render_html_report
from hangwatch.rules import run_all

snap = load_snapshot(Path(f"/tmp/hw/{_hw_label}"))
snap.source = f"samples/{_hw_label}"
findings = run_all(snap, RuleConfig())
mode, ai_text = explain_findings(snap, findings, offline=True)
render_html_report(snap, findings, options=ReportOptions(mode=mode, ai_explanation=ai_text))
`);
  setIframeHtml(html);
  const ms = Math.round(performance.now() - t0);
  setStatus(`Done: ${label} analyzed locally in ${ms} ms.`);
}

async function runVerify(beforeName, afterName) {
  setStatus(`Comparing ${beforeName} -> ${afterName}...`);
  const t0 = performance.now();
  await writeVirtualFolder("/tmp/hw/before", await fetchSampleFiles(beforeName));
  await writeVirtualFolder("/tmp/hw/after", await fetchSampleFiles(afterName));
  pyodide.globals.set("_hw_b", beforeName);
  pyodide.globals.set("_hw_a", afterName);
  const html = await pyodide.runPythonAsync(`
from dataclasses import replace
from pathlib import Path
from hangwatch.verify import render_verify_html, verify_folders

res = verify_folders(Path("/tmp/hw/before"), Path("/tmp/hw/after"))
res = replace(res, before_source=f"samples/{_hw_b}", after_source=f"samples/{_hw_a}")
render_verify_html(res)
`);
  setIframeHtml(html);
  const ms = Math.round(performance.now() - t0);
  setStatus(`Verified ${beforeName} -> ${afterName} in ${ms} ms.`);
}

function wireTabs() {
  const tabA = document.getElementById("tab-analyze");
  const tabV = document.getElementById("tab-verify");
  const paneA = document.getElementById("pane-analyze");
  const paneV = document.getElementById("pane-verify");
  tabA.addEventListener("click", () => {
    tabA.setAttribute("aria-selected", "true");
    tabV.setAttribute("aria-selected", "false");
    paneA.style.display = "";
    paneV.style.display = "none";
  });
  tabV.addEventListener("click", () => {
    tabA.setAttribute("aria-selected", "false");
    tabV.setAttribute("aria-selected", "true");
    paneA.style.display = "none";
    paneV.style.display = "";
  });
}

async function handleFileList(fileList) {
  const entries = {};
  for (const file of fileList) {
    entries[file.name] = await file.text();
  }
  if (Object.keys(entries).length > 0) {
    await runAnalyzeFiles("dropped_capture", entries);
  }
}

async function boot() {
  wireTabs();
  const manRes = await fetch("app/samples/manifest.json");
  manifest = await manRes.json();
  const names = Object.keys(manifest);
  for (const selId of ["sample-select", "before-select", "after-select"]) {
    const sel = document.getElementById(selId);
    names.forEach((n) => {
      const opt = document.createElement("option");
      opt.value = n;
      opt.textContent = n;
      sel.appendChild(opt);
    });
  }
  if (names.includes("incident_fixed")) {
    document.getElementById("after-select").value = "incident_fixed";
  }

  pyodide = await loadPyodide();
  const zipBuf = await (await fetch("app/hangwatch.zip")).arrayBuffer();
  pyodide.unpackArchive(zipBuf, "zip", { extractDir: "/tmp/hw_pkg" });
  await pyodide.runPythonAsync("import sys; sys.path.insert(0, '/tmp/hw_pkg')");
  setStatus("Hangwatch engine ready (100% local in browser).");

  document.getElementById("btn-run-sample").addEventListener("click", async () => {
    const name = document.getElementById("sample-select").value;
    await runAnalyzeFiles(name, await fetchSampleFiles(name));
  });
  document.getElementById("btn-run-paste").addEventListener("click", async () => {
    const text = document.getElementById("pidin-paste").value;
    if (!text.trim()) return;
    await runAnalyzeFiles("pasted_pidin", { "pidin.txt": text });
  });
  document.getElementById("btn-run-verify").addEventListener("click", async () => {
    const b = document.getElementById("before-select").value;
    const a = document.getElementById("after-select").value;
    await runVerify(b, a);
  });
  document.getElementById("file-input").addEventListener("change", (ev) => {
    handleFileList(ev.target.files);
  });
  const dz = document.getElementById("dropzone");
  dz.addEventListener("dragover", (ev) => { ev.preventDefault(); dz.classList.add("drag"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("drag"));
  dz.addEventListener("drop", (ev) => {
    ev.preventDefault();
    dz.classList.remove("drag");
    handleFileList(ev.dataTransfer.files);
  });

  if (names.includes("incident_bugs")) {
    await runAnalyzeFiles("incident_bugs", await fetchSampleFiles("incident_bugs"));
  }
}

boot().catch((err) => setStatus(`Error: ${err}`));
