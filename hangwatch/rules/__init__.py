"""Rule runner combining all Hangwatch diagnostic checks and multi-snapshot persistence."""

from __future__ import annotations

from dataclasses import replace

from hangwatch.model import SEVERITY_ORDER, Finding, RuleConfig, Severity, Snapshot, Thread
from hangwatch.rules.buildfile import check_buildfiles
from hangwatch.rules.cpu import check_cpu_hogs
from hangwatch.rules.deadlock import check_deadlocks
from hangwatch.rules.hostage import check_hostage
from hangwatch.rules.inversion import check_priority_inversion
from hangwatch.rules.logs import check_logs
from hangwatch.rules.mutex import check_mutex_deadlocks
from hangwatch.rules.orphan import check_orphaned_mutexes
from hangwatch.rules.refs import attach_source_refs
from hangwatch.rules.saturation import check_server_saturation
from hangwatch.rules.starvation import check_starvation

_DOWNGRADE: dict[Severity, Severity] = {
    "critical": "high",
    "high": "medium",
    "medium": "low",
    "low": "low",
}
_MIN_MULTI_FRAMES = 2
_PERSIST_UPGRADE_FRAMES = 3
_UPGRADE_ON_PERSIST = frozenset({"priority_inversion", "hostage"})


def _frame_findings(snapshot: Snapshot, frame: list[Thread], cfg: RuleConfig) -> list[Finding]:
    """Run thread-state rules on a single thread snapshot frame."""
    frame_snap = replace(snapshot, threads=frame)
    return [
        *check_deadlocks(frame_snap),
        *check_mutex_deadlocks(frame_snap, cfg),
        *check_orphaned_mutexes(frame_snap),
        *check_priority_inversion(frame_snap),
        *check_hostage(frame_snap),
        *check_starvation(frame_snap, cfg),
        *check_server_saturation(frame_snap),
    ]


def _finding_key(finding: Finding) -> tuple[str, tuple[int, ...], str]:
    """Stable identity key for tracking a finding across snapshots."""
    return (finding.rule_id, tuple(sorted(finding.pids)), finding.title)


def _evaluate_persistence(snapshot: Snapshot, cfg: RuleConfig) -> list[Finding]:
    """Run thread-state rules across all frames and annotate persistence or downgrade transients."""
    frames = snapshot.thread_snapshots
    total = len(frames)
    if total < _MIN_MULTI_FRAMES:
        return [
            *check_deadlocks(snapshot),
            *check_mutex_deadlocks(snapshot, cfg),
            *check_orphaned_mutexes(snapshot),
            *check_priority_inversion(snapshot),
            *check_hostage(snapshot),
            *check_starvation(snapshot, cfg),
            *check_server_saturation(snapshot),
        ]

    counts: dict[tuple[str, tuple[int, ...], str], int] = {}
    latest: dict[tuple[str, tuple[int, ...], str], Finding] = {}
    for frame in frames:
        for finding in _frame_findings(snapshot, frame, cfg):
            key = _finding_key(finding)
            counts[key] = counts.get(key, 0) + 1
            latest[key] = finding

    span = round((total - 1) * snapshot.interval_s)
    results: list[Finding] = []
    for key, finding in latest.items():
        seen = counts[key]
        if seen == 1:
            finding.severity = _DOWNGRADE[finding.severity]
            finding.persistence = f"transient (1/{total} snapshots over {span} s)"
        else:
            if (
                finding.rule_id in _UPGRADE_ON_PERSIST
                and seen == total
                and total >= _PERSIST_UPGRADE_FRAMES
            ):
                finding.severity = "critical"
            finding.persistence = f"{seen}/{total} snapshots over {span} s"
        results.append(finding)
    return results


def run_all(snapshot: Snapshot, config: RuleConfig | None = None) -> list[Finding]:
    """Run all diagnostic rules against ``snapshot`` and sort findings by severity."""
    cfg = config or RuleConfig()
    findings = _evaluate_persistence(snapshot, cfg)
    findings.extend(check_cpu_hogs(snapshot, cfg))
    findings.extend(check_logs(snapshot, cfg))
    findings.extend(check_buildfiles(snapshot, cfg))
    attach_source_refs(snapshot, findings)
    findings.sort(key=lambda item: (SEVERITY_ORDER[item.severity], item.rule_id, item.title))
    return findings
