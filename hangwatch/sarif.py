"""SARIF 2.1.0 serializer for ``hangwatch check --sarif`` and GitHub Code Scanning."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from hangwatch import __version__
from hangwatch.model import SEVERITY_ORDER, Finding, Severity, Snapshot
from hangwatch.report.html import build_verdict

_SARIF_SCHEMA = (
    "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/"
    "sarif-schema-2.1.0.json"
)
_BUILDFILE_LOC_RE = re.compile(r"([A-Za-z0-9_.\-/]+\.build):(\d+)")

_LEVEL_MAP: dict[Severity, str] = {
    "critical": "error",
    "high": "error",
    "medium": "warning",
    "low": "note",
}


def _artifact_location(snapshot: Snapshot, finding: Finding) -> tuple[str, int]:
    """Resolve ``(uri, start_line)`` for a finding's primary physical location."""
    source = snapshot.source.replace("\\", "/").rstrip("/")
    if finding.rule_id.startswith("buildfile_"):
        for text in (*finding.evidence, finding.title):
            match = _BUILDFILE_LOC_RE.search(text)
            if match:
                rel = match.group(1)
                uri = f"{source}/{rel}" if source and not rel.startswith(source) else rel
                return uri, max(1, int(match.group(2)))
    count = len(snapshot.thread_snapshots)
    default_file = f"pidin_{count}.txt" if count > 1 else "pidin.txt"
    uri = f"{source}/{default_file}" if source and not source.startswith("<") else default_file
    return Path(uri).as_posix(), 1


def _build_rules(findings: list[Finding]) -> list[dict[str, Any]]:
    """Build deduplicated SARIF ``tool.driver.rules`` entries."""
    seen: dict[str, dict[str, Any]] = {}
    for finding in findings:
        if finding.rule_id in seen:
            continue
        seen[finding.rule_id] = {
            "id": finding.rule_id,
            "name": finding.rule_id,
            "shortDescription": {"text": finding.rule_id.replace("_", " ").title()},
        }
    return list(seen.values())


def render_sarif(snapshot: Snapshot, findings: list[Finding]) -> dict[str, Any]:
    """Build a SARIF 2.1.0 log dictionary for ``findings``."""
    results: list[dict[str, Any]] = []
    for finding in findings:
        uri, start_line = _artifact_location(snapshot, finding)
        results.append(
            {
                "ruleId": finding.rule_id,
                "level": _LEVEL_MAP[finding.severity],
                "message": {"text": f"{finding.title} — Fix: {finding.fix}"},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": uri},
                            "region": {"startLine": start_line},
                        }
                    }
                ],
            }
        )
    return {
        "$schema": _SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Hangwatch",
                        "version": __version__,
                        "rules": _build_rules(findings),
                    }
                },
                "results": results,
            }
        ],
    }


def release_gate_status(findings: list[Finding], fail_on: Severity = "high") -> tuple[bool, str]:
    """Return ``(passed, label)`` such as ``RELEASE GATE: BLOCKED (2 critical, 1 high)``."""
    cutoff = SEVERITY_ORDER[fail_on]
    blocking = [f for f in findings if SEVERITY_ORDER[f.severity] <= cutoff]
    if not blocking:
        return True, "RELEASE GATE: PASS"
    counts: list[str] = []
    for level in ("critical", "high", "medium"):
        n = sum(1 for f in blocking if f.severity == level)
        if n > 0:
            counts.append(f"{n} {level}")
    return False, f"RELEASE GATE: BLOCKED ({', '.join(counts)})"


def render_markdown_summary(
    snapshot: Snapshot,
    findings: list[Finding],
    fail_on: Severity = "high",
) -> str:
    """Render a compact Markdown summary suitable for PR comments or ``$GITHUB_STEP_SUMMARY``."""
    _, gate_label = release_gate_status(findings, fail_on)
    verdict = build_verdict(findings)
    lines = [
        f"## Hangwatch — {gate_label}",
        "",
        f"**Capture:** `{snapshot.source}` | **Verdict:** {verdict}",
        "",
    ]
    visible = [f for f in findings if f.severity != "low"]
    if not visible:
        lines.append("No critical, high, or medium findings detected.")
        return "\n".join(lines) + "\n"
    lines.extend(
        [
            "| Severity | Rule | Title | Ref |",
            "| --- | --- | --- | --- |",
        ]
    )
    for finding in visible:
        ref = f"`{finding.source_refs[0]}`" if finding.source_refs else "-"
        lines.append(
            f"| **{finding.severity.upper()}** | `{finding.rule_id}` | {finding.title} | {ref} |"
        )
    lines.extend(["", f"**Top recommended fix:** {visible[0].fix}", ""])
    return "\n".join(lines)
