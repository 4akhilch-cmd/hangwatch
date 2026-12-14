"""CPU hog detection rule based on ``hogs`` CPU-equivalent utilization."""

from __future__ import annotations

from qnx_lens.model import Finding, RuleConfig, Snapshot


def check_cpu_hogs(snapshot: Snapshot, config: RuleConfig) -> list[Finding]:
    """Flag non-idle processes exceeding ``config.cpu_threshold`` CPU equivalents."""
    findings: list[Finding] = []
    for proc in snapshot.cpu:
        if proc.is_idle or proc.cpu_equiv < config.cpu_threshold:
            continue
        full_name = snapshot.process_name_for_pid(proc.pid)
        running_lines = [
            t.raw_line for t in snapshot.threads if t.pid == proc.pid and t.state == "RUNNING"
        ]
        hogs_line = (
            f"hogs: pid={proc.pid} name={proc.name} msec={proc.msec} "
            f"pids={proc.pids_pct:.0f}% sys={proc.sys_pct:.0f}% "
            f"cpu_equiv={proc.cpu_equiv:.2f}/{snapshot.ncpus}"
        )
        findings.append(
            Finding(
                rule_id="cpu_hog",
                severity="medium",
                title=(
                    f"CPU hog: {full_name} (pid {proc.pid}) using "
                    f"{proc.cpu_equiv:.2f} CPUs ({proc.pids_pct:.0f}% total)"
                ),
                evidence=[hogs_line, *running_lines],
                explanation=(
                    f"Process '{full_name}' (pid {proc.pid}) consumed {proc.pids_pct:.0f}% of "
                    f"total system CPU across {snapshot.ncpus} CPU(s) "
                    f"({proc.cpu_equiv:.2f} CPU-equivalents), exceeding the "
                    f"{config.cpu_threshold:.2f} threshold."
                ),
                fix=(
                    "Profile the hot loop with tracelogger / QNX System Profiler, replace "
                    "busy-waiting with event-driven IPC or timers, or cap execution with "
                    "SCHED_SPORADIC or Adaptive Partitioning (APS)."
                ),
                pids=[proc.pid],
            )
        )
    return findings
