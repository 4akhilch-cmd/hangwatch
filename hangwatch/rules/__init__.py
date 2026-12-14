"""Rule runner combining all Hangwatch diagnostic checks."""

from __future__ import annotations

from hangwatch.model import SEVERITY_ORDER, Finding, RuleConfig, Snapshot
from hangwatch.rules.buildfile import check_buildfiles
from hangwatch.rules.cpu import check_cpu_hogs
from hangwatch.rules.deadlock import check_deadlocks
from hangwatch.rules.logs import check_logs
from hangwatch.rules.starvation import check_starvation


def run_all(snapshot: Snapshot, config: RuleConfig | None = None) -> list[Finding]:
    """Run all diagnostic rules against ``snapshot`` and sort findings by severity."""
    cfg = config or RuleConfig()
    findings: list[Finding] = []
    findings.extend(check_deadlocks(snapshot))
    findings.extend(check_starvation(snapshot, cfg))
    findings.extend(check_cpu_hogs(snapshot, cfg))
    findings.extend(check_logs(snapshot, cfg))
    findings.extend(check_buildfiles(snapshot, cfg))
    findings.sort(key=lambda item: (SEVERITY_ORDER[item.severity], item.rule_id, item.title))
    return findings
