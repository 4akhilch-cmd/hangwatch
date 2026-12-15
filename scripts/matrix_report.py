"""Summarise the live detection matrix (samples/matrix/<mode>_<k>) into docs/evidence.

Each run folder holds one real capture from the QNX 8.0 target (``target/run_demo.sh``)
and ``findings.json`` from ``hangwatch analyze --json``. Detection latency is measured
per run from that run's own slog2 lines (filtered to the run's demo pids): from the
moment a hang forms to the ``HANG ... confirmed`` line of ``hangwatchd``.
Only our own demo programs are measured (QNX licence: no benchmarks of QNX itself).
"""

from __future__ import annotations

import csv
import json
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TS_RE = re.compile(r"^[A-Z][a-z]{2}\s+\d+\s+(\d{2}):(\d{2}):(\d{2}\.\d+)\s+\S+\.(\d+)\s")
LOCK_DELAY_S = 0.2  # mutex_demo takes its second lock 200 ms after starting
MAX_LATENCY_S = 60.0
SEVERE = {"critical", "high"}
DEMOS = ("deadlock_demo", "mutex_demo", "hog_demo", "inversion_demo", "orphan_demo")


@dataclass(frozen=True)
class Spec:
    """One scenario of the matrix."""

    mode: str
    runs: int
    expected: frozenset[str]
    label: str


SPECS = (
    Spec(
        "bugs",
        10,
        frozenset({"deadlock", "mutex_deadlock", "starvation"}),
        "IPC + mutex deadlock + starvation",
    ),
    Spec("fixed", 10, frozenset(), "no critical/high finding"),
    Spec("healthy", 5, frozenset(), "no critical/high finding"),
    Spec("inversion", 5, frozenset({"priority_inversion"}), "priority inversion"),
    Spec("inversion_fixed", 5, frozenset(), "no critical/high finding"),
    Spec("orphan", 5, frozenset({"orphaned_mutex"}), "orphaned mutex"),
    Spec("orphan_fixed", 5, frozenset(), "no critical/high finding"),
    Spec("hostage", 5, frozenset({"hostage"}), "hostage (server stopped)"),
    Spec("hostage_fixed", 5, frozenset(), "no critical/high finding"),
)


@dataclass
class Row:
    """Aggregated result of one scenario."""

    spec: Spec
    done: int = 0
    passed: int = 0
    false_alarms: int = 0
    ipc: list[float] = field(default_factory=list)
    mutex: list[float] = field(default_factory=list)


def _demo_pids(run: Path) -> set[int]:
    """Pids of our demo programs in the run's first pidin snapshot."""
    pidin = run / "pidin_1.txt"
    if not pidin.is_file():
        return set()
    return {
        int(line.split()[0])
        for line in pidin.read_text(errors="replace").splitlines()
        if any(d in line for d in DEMOS) and line.split()[0].isdigit()
    }


def _hang_start(message: str, ts: float, starts: dict[str, float]) -> None:
    """Record when a hang formed (the later of the two MsgSend lines, mutex start + 200 ms)."""
    if "MsgSend to peer" in message:
        starts["ipc"] = max(starts.get("ipc", ts), ts)
    elif "mutex_demo running" in message:
        starts["mutex"] = ts + LOCK_DELAY_S


def latencies(run: Path) -> dict[str, float]:
    """Per-kind detection latency for this run, from its own slog2 lines."""
    slog = run / "slog2info.txt"
    pids = _demo_pids(run)
    if not slog.is_file() or not pids:
        return {}
    starts: dict[str, float] = {}
    found: dict[str, float] = {}
    for line in slog.read_text(errors="replace").splitlines():
        m = TS_RE.match(line)
        if not m:
            continue
        ts = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        if int(m.group(4)) in pids:
            _hang_start(line, ts, starts)
        elif "HANG" in line and "confirmed" in line and any(f"{p}/" in line for p in pids):
            kind = "ipc" if "ipc cycle" in line else "mutex"
            if kind in starts and 0 <= ts - starts[kind] < MAX_LATENCY_S:
                found.setdefault(kind, round(ts - starts[kind], 2))
    return found


def _judge(spec: Spec, findings: list[dict[str, str]]) -> tuple[bool, bool]:
    """(passed, false_alarm) for one run."""
    rules = {f["rule_id"] for f in findings}
    unexpected = {f["rule_id"] for f in findings if f["severity"] in SEVERE} - spec.expected
    return spec.expected <= rules and not unexpected, bool(unexpected)


def evaluate(root: Path) -> tuple[list[Row], list[dict[str, object]]]:
    """Score every run folder under ``root``."""
    rows: list[Row] = []
    csv_rows: list[dict[str, object]] = []
    for spec in SPECS:
        row = Row(spec)
        for k in range(1, spec.runs + 1):
            run = root / f"{spec.mode}_{k}"
            fp = run / "findings.json"
            if not fp.is_file():
                continue
            findings = json.loads(fp.read_text(encoding="utf-8")).get("findings", [])
            ok, alarm = _judge(spec, findings)
            lat = latencies(run) if spec.mode == "bugs" else {}
            row.done += 1
            row.passed += ok
            row.false_alarms += alarm
            row.ipc += [lat["ipc"]] if "ipc" in lat else []
            row.mutex += [lat["mutex"]] if "mutex" in lat else []
            csv_rows.append(
                {
                    "scenario": spec.mode,
                    "run": k,
                    "passed": int(ok),
                    "unexpected_high": int(alarm),
                    "rules_found": ";".join(sorted({f["rule_id"] for f in findings})),
                    "ipc_detect_s": lat.get("ipc", ""),
                    "mutex_detect_s": lat.get("mutex", ""),
                }
            )
        rows.append(row)
    return rows, csv_rows


def _span(values: list[float]) -> str:
    if not values:
        return "-"
    return f"{min(values):.1f} / {statistics.median(values):.1f} / {max(values):.1f} s"


def write(rows: list[Row], csv_rows: list[dict[str, object]], ev_dir: Path) -> None:
    """Write MATRIX.md and matrix.csv."""
    ev_dir.mkdir(parents=True, exist_ok=True)
    with (ev_dir / "matrix.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(csv_rows[0]) if csv_rows else ["scenario"])
        writer.writeheader()
        writer.writerows(csv_rows)
    lines = [
        "# Live detection matrix (QNX 8.0, QEMU x86_64)",
        "",
        "Every run is a fresh start of the scenario on the real target (`target/run_demo.sh`),",
        "three `pidin` + `/dev/hangwatch` snapshots 2 s apart, then `hangwatch analyze --json`.",
        "Only our own demo programs are measured. A run passes when every expected rule is",
        "found and no other critical/high finding is reported.",
        "",
        "| Scenario | Expected | Runs | Passed | Unexpected critical/high "
        "| IPC detect (min/median/max) | Mutex detect |",
        "| --- | --- | ---: | ---: | ---: | --- | --- |",
    ]
    lines += [
        f"| `{r.spec.mode}` | {r.spec.label} | {r.done} | {r.passed}/{r.done} | {r.false_alarms} "
        f"| {_span(r.ipc)} | {_span(r.mutex)} |"
        for r in rows
        if r.done
    ]
    lines += [
        "",
        "Detection time: from the second `MsgSend()` (IPC) or the second lock attempt (mutex) to",
        "`hangwatchd`'s `HANG ... confirmed` slog2 line, with 1 s scans and 3 confirmations,",
        "using only that run's own processes.",
        "",
        "Reproduce from WSL: `bash scripts/matrix.sh` (captures + report) or",
        "`SKIP_CAPTURE=1 bash scripts/matrix.sh` (re-score existing runs). Per-run data:",
        "[`matrix.csv`](matrix.csv).",
    ]
    (ev_dir / "MATRIX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    """Entry point: ``matrix_report.py [samples/matrix] [docs/evidence]``."""
    root = Path(argv[0]) if argv else ROOT / "samples" / "matrix"
    ev_dir = Path(argv[1]) if len(argv) > 1 else ROOT / "docs" / "evidence"
    rows, csv_rows = evaluate(root)
    write(rows, csv_rows, ev_dir)
    for r in rows:
        print(f"{r.spec.mode:16s} {r.passed}/{r.done} passed, {r.false_alarms} unexpected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
