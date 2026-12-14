"""CPU hog detection rule based on ``hogs`` CPU-equivalent utilization."""

from __future__ import annotations

from hangwatch.model import Finding, ProcessCpu, RuleConfig, Snapshot


def _make_cpu_finding(snapshot: Snapshot, proc: ProcessCpu, threshold: float) -> Finding:
    """Build a :class:`Finding` for a non-idle process exceeding ``threshold``."""
    full_name = snapshot.process_name_for_pid(proc.pid)
    short_name = snapshot.process_basename_for_pid(proc.pid)
    running_lines = [
        t.raw_line for t in snapshot.threads if t.pid == proc.pid and t.state == "RUNNING"
    ]
    hogs_line = (
        f"hogs: pid={proc.pid} name={proc.name} msec={proc.msec} "
        f"pids={proc.pids_pct:.0f}% sys={proc.sys_pct:.0f}% "
        f"cpu_equiv={proc.cpu_equiv:.2f}/{snapshot.ncpus}"
    )
    return Finding(
        rule_id="cpu_hog",
        severity="medium",
        title=(
            f"CPU hog: {short_name} (pid {proc.pid}) using "
            f"{proc.cpu_equiv:.2f} CPUs ({proc.pids_pct:.0f}% total)"
        ),
        evidence=[hogs_line, *running_lines],
        explanation=(
            f"Process '{full_name}' (pid {proc.pid}) consumed {proc.pids_pct:.0f}% of "
            f"total system CPU across {snapshot.ncpus} CPU(s) "
            f"({proc.cpu_equiv:.2f} CPU-equivalents), exceeding the {threshold:.2f} threshold."
        ),
        fix=(
            "Lower the hog thread's priority below real-time control loops, configure "
            "SCHED_SPORADIC (sched_ss_low_priority, sched_ss_repl_period, "
            "sched_ss_init_budget), move it to another CPU with "
            "ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET_INHERIT), or add a yield/sleep "
            "in the busy loop."
        ),
        pids=[proc.pid],
    )


def check_cpu_hogs(snapshot: Snapshot, config: RuleConfig) -> list[Finding]:
    """Flag non-idle processes exceeding ``config.cpu_threshold`` CPU equivalents."""
    return [
        _make_cpu_finding(snapshot, proc, config.cpu_threshold)
        for proc in snapshot.cpu
        if not proc.is_idle and proc.cpu_equiv >= config.cpu_threshold
    ]
