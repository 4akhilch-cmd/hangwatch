"""Attach exact ``file:line`` / JSON path evidence references to findings."""

from __future__ import annotations

import re

from hangwatch.model import Finding, Snapshot

_BUILD_REF_RE = re.compile(r"([A-Za-z0-9_.\-/]+\.build:\d+)")
_MAX_REFS = 4


def _dedupe(items: list[str]) -> list[str]:
    """Return up to ``_MAX_REFS`` unique non-empty references in order."""
    seen: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.append(item)
            if len(seen) >= _MAX_REFS:
                break
    return seen


def _thread_and_daemon_refs(snapshot: Snapshot, finding: Finding, ev_set: set[str]) -> list[str]:
    """Collect daemon cycle and thread ``file:line`` references for ``finding``."""
    refs: list[str] = []
    if finding.rule_id in {"deadlock", "mutex_deadlock"}:
        kind = "ipc" if finding.rule_id == "deadlock" else "mutex"
        refs.extend(c.source_ref for c in snapshot.daemon_cycles if c.kind == kind and c.source_ref)
    pid_set = set(finding.pids)
    refs.extend(
        t.source_ref
        for t in snapshot.threads
        if t.source_ref and (t.raw_line in ev_set or (t.pid in pid_set and t.state != "RECEIVE"))
    )
    return refs


def _cpu_and_log_refs(snapshot: Snapshot, finding: Finding, ev_set: set[str]) -> list[str]:
    """Collect ``hogs.txt`` and ``slog2info.txt`` line references for ``finding``."""
    refs: list[str] = []
    if finding.rule_id in {"cpu_hog", "starvation"}:
        pid_set = set(finding.pids)
        refs.extend(p.source_ref for p in snapshot.cpu if p.pid in pid_set and p.source_ref)
    refs.extend(ev.source_ref for ev in snapshot.logs if ev.raw_line in ev_set and ev.source_ref)
    return refs


def _refs_for_finding(snapshot: Snapshot, finding: Finding) -> list[str]:
    """Collect exact source references for one finding from ``snapshot``."""
    if finding.rule_id.startswith("buildfile_"):
        refs: list[str] = []
        for text in (*finding.evidence, finding.title):
            refs.extend(_BUILD_REF_RE.findall(text))
        return _dedupe(refs)
    ev_set = set(finding.evidence)
    return _dedupe(
        _thread_and_daemon_refs(snapshot, finding, ev_set)
        + _cpu_and_log_refs(snapshot, finding, ev_set)
    )


def attach_source_refs(snapshot: Snapshot, findings: list[Finding]) -> None:
    """Populate ``finding.source_refs`` in place for every finding."""
    for finding in findings:
        if not finding.source_refs:
            finding.source_refs = _refs_for_finding(snapshot, finding)
