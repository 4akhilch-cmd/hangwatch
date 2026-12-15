#!/usr/bin/env bash
# Run Hangwatch detection matrix against the live QNX 8.0 QEMU target (run from WSL).
# Records only measurements of our own demo programs (deadlock_demo, hog_demo,
# mutex_demo, inversion_demo, hangwatchd) per the QNX non-commercial licence.
set -uo pipefail

REPO="/mnt/c/dev/qnx-lens"
OUT_ROOT="$REPO/samples/matrix"
EV_DIR="$REPO/docs/evidence"
mkdir -p "$OUT_ROOT" "$EV_DIR"

echo "[matrix] Reinstalling hangwatch into ~/hwvenv..."
rm -rf ~/hwsrc && mkdir -p ~/hwsrc
cp -r "$REPO/hangwatch" "$REPO/pyproject.toml" "$REPO/README.md" "$REPO/LICENSE" ~/hwsrc/
~/hwvenv/bin/pip -q install --force-reinstall --no-deps ~/hwsrc

run_scenario() {
  local mode="$1"
  local count="$2"
  for k in $(seq 1 "$count"); do
    local rel="matrix/${mode}_${k}"
    local dir="$REPO/samples/$rel"
    echo "[matrix] $mode ($k/$count)..."
    bash "$REPO/target/run_demo.sh" "$mode" "$rel" >/dev/null 2>&1 || true
    ~/hwvenv/bin/hangwatch analyze "$dir" --offline --json "$dir/findings.json" >/dev/null 2>&1 || true
  done
}

run_scenario bugs 10
run_scenario fixed 10
run_scenario healthy 5
run_scenario inversion 5
run_scenario inversion_fixed 5

~/hwvenv/bin/python - "$OUT_ROOT" "$EV_DIR" <<'PY'
import csv, json, re, statistics, sys
from pathlib import Path

out_root = Path(sys.argv[1])
ev_dir = Path(sys.argv[2])

SPECS = [
    ("bugs", 10, {"deadlock", "mutex_deadlock", "starvation"}, "IPC + mutex deadlock + starvation"),
    ("fixed", 10, set(), "0 critical/high"),
    ("healthy", 5, set(), "0 critical/high"),
    ("inversion", 5, {"priority_inversion"}, "Priority inversion"),
    ("inversion_fixed", 5, set(), "0 critical/high"),
]

TS_RE = re.compile(r"^[A-Z][a-z]{2}\s+\d+\s+(\d{2}):(\d{2}):(\d{2}\.\d+)")

def parse_sec(line: str) -> float | None:
    m = TS_RE.match(line)
    if not m:
        return None
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))

def detect_latencies(slog_path: Path) -> list[float]:
    if not slog_path.is_file():
        return []
    lines = slog_path.read_text(encoding="utf-8", errors="replace").splitlines()
    ipc_start = None
    mutex_start = None
    lats = []
    for line in lines:
        ts = parse_sec(line)
        if ts is None:
            continue
        if "MsgSend to peer" in line:
            ipc_start = ts
        elif "mutex_demo running" in line:
            mutex_start = ts + 0.2
        elif "HANG" in line and "confirmed" in line:
            if "ipc" in line.lower() and ipc_start is not None:
                dt = ts - ipc_start
                if 0.0 <= dt < 60.0:
                    lats.append(round(dt, 2))
                    ipc_start = None
            elif "mutex" in line.lower() and mutex_start is not None:
                dt = ts - mutex_start
                if 0.0 <= dt < 60.0:
                    lats.append(round(dt, 2))
                    mutex_start = None
    return lats

csv_rows = []
md_rows = []
for mode, runs, expected_rules, exp_label in SPECS:
    caught = 0
    false_alarms = 0
    latencies: list[float] = []
    for k in range(1, runs + 1):
        d = out_root / f"{mode}_{k}"
        fp = d / "findings.json"
        if not fp.is_file():
            continue
        data = json.loads(fp.read_text(encoding="utf-8"))
        findings = data.get("findings", [])
        rule_ids = {f["rule_id"] for f in findings}
        severe = [f for f in findings if f["severity"] in {"critical", "high"}]
        if expected_rules:
            ok = expected_rules.issubset(rule_ids)
            if ok:
                caught += 1
            allowed = expected_rules | ({"starvation"} if mode == "inversion" else set())
            extra = [f for f in severe if f["rule_id"] not in allowed]
            if extra:
                false_alarms += 1
        else:
            ok = len(severe) == 0
            if ok:
                caught += 1
            else:
                false_alarms += 1
        lats = detect_latencies(d / "slog2info.txt") if mode == "bugs" else []
        latencies.extend(lats)
        csv_rows.append({
            "scenario": mode,
            "run": k,
            "expected": exp_label,
            "passed": int(ok),
            "false_alarm": int(not ok and not expected_rules),
            "rules_found": ";".join(sorted(rule_ids)),
            "detect_s": f"{min(lats):.2f}" if lats else "",
        })
    if latencies:
        lat_str = f"{min(latencies):.2f} / {statistics.median(latencies):.2f} / {max(latencies):.2f} s"
    else:
        lat_str = "n/a"
    md_rows.append((mode, runs, exp_label, f"{caught}/{runs}", false_alarms, lat_str))

with (ev_dir / "matrix.csv").open("w", newline="", encoding="utf-8") as fh:
    writer = csv.DictWriter(
        fh, fieldnames=["scenario", "run", "expected", "passed", "false_alarm", "rules_found", "detect_s"]
    )
    writer.writeheader()
    writer.writerows(csv_rows)

lines = [
    "# Hangwatch Live Detection Matrix (QNX Neutrino 8.0)",
    "",
    "Executed against the live QNX 8.0 x86_64 QEMU target (`192.168.122.50`) via `scripts/matrix.sh`.",
    "Only measurements of our own demo programs (`deadlock_demo`, `hog_demo`, `mutex_demo`, `inversion_demo`, `hangwatchd`) are recorded.",
    "",
    "| Scenario | Runs | Expected | Caught / Clean | False Alarms | Detection Latency (min / median / max) |",
    "| --- | ---: | --- | ---: | ---: | --- |",
]
for mode, runs, exp_label, caught_str, fa, lat_str in md_rows:
    lines.append(f"| `{mode}` | {runs} | {exp_label} | {caught_str} | {fa} | {lat_str} |")
lines.extend([
    "",
    "## Reproduction",
    "",
    "```bash",
    "bash scripts/matrix.sh",
    "```",
    "",
    "Raw per-run results: [`matrix.csv`](matrix.csv).",
])
(ev_dir / "MATRIX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("[matrix] Wrote docs/evidence/MATRIX.md and docs/evidence/matrix.csv")
PY
