"""Measure full-system QNX 8.0 process/thread noise across published and matrix captures."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from hangwatch.collect import load_snapshot
from hangwatch.model import RuleConfig
from hangwatch.rules import run_all

ROOT = Path(__file__).resolve().parent.parent
DEMO_PROCS = frozenset(
    {"deadlock_demo", "mutex_demo", "hog_demo", "inversion_demo", "orphan_demo", "hangwatchd"}
)
SYSTEM_MARKERS = (
    "procnto-smp-instr",
    "slogger2",
    "io-sock",
    "devb-",
    "pipe",
    "random",
    "dumper",
    "sshd",
)


@dataclass(frozen=True)
class CaptureNoise:
    """Real process, thread, and system-noise summary for one capture folder."""

    name: str
    processes: int
    threads: int
    system_procs: list[str]
    states: dict[str, int]
    severities: dict[str, int]
    system_false_alarms: int


def summarize_capture(folder: Path) -> CaptureNoise:
    """Parse ``folder`` and count processes, threads, system daemons, states, and false alarms."""
    snap = load_snapshot(folder)
    findings = run_all(snap, RuleConfig())
    by_pid = {t.pid: Path(t.process_name).name or t.process_name for t in snap.threads}
    proc_names = set(by_pid.values())
    sys_present = sorted(
        name for name in proc_names if any(name.startswith(m) for m in SYSTEM_MARKERS)
    )
    states = dict(Counter(t.state for t in snap.threads))
    severities = dict(Counter(f.severity for f in findings))
    sys_fa = 0
    for f in findings:
        if f.severity not in {"critical", "high"}:
            continue
        involved_names = {by_pid.get(pid, "") for pid in f.pids}
        if involved_names and involved_names.isdisjoint(DEMO_PROCS):
            sys_fa += 1
    return CaptureNoise(
        name=folder.relative_to(ROOT).as_posix() if folder.is_relative_to(ROOT) else folder.name,
        processes=len(by_pid),
        threads=len(snap.threads),
        system_procs=sys_present,
        states=states,
        severities=severities,
        system_false_alarms=sys_fa,
    )


def summarize_all(samples_dir: Path | None = None) -> list[CaptureNoise]:
    """Summarize every ``samples/incident_*`` folder (and ``samples/matrix/*`` if present)."""
    base = samples_dir or (ROOT / "samples")
    targets = sorted(
        p
        for p in base.glob("incident_*")
        if p.is_dir() and not p.name.startswith("incident_system")
    )  # incident_system_*: hangs injected into QNX system servers on purpose
    matrix_dir = base / "matrix"
    if matrix_dir.is_dir():
        targets.extend(sorted(p for p in matrix_dir.iterdir() if p.is_dir()))
    return [summarize_capture(p) for p in targets]


def main() -> int:
    """Print a Markdown summary table of full-system process/thread noise across captures."""
    rows = summarize_all()
    print(
        "| Capture | Processes | Threads | System daemons | Critical/High | System false alarms |"
    )
    print("| --- | ---: | ---: | --- | ---: | ---: |")
    for r in rows:
        sev = r.severities.get("critical", 0) + r.severities.get("high", 0)
        daemons = ", ".join(r.system_procs[:6])
        print(
            f"| `{r.name}` | {r.processes} | {r.threads} | {daemons} | {sev} | "
            f"{r.system_false_alarms} |"
        )
    if rows:
        min_p, max_p = min(r.processes for r in rows), max(r.processes for r in rows)
        min_t, max_t = min(r.threads for r in rows), max(r.threads for r in rows)
        total_fa = sum(r.system_false_alarms for r in rows)
        print(
            f"\nSummary: {len(rows)} captures, {min_p}-{max_p} processes, "
            f"{min_t}-{max_t} threads, {total_fa} system-thread false alarms."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
