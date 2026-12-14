"""Slog2 log anomaly detection for repeated bursts and error-like messages."""

from __future__ import annotations

import re
from collections import defaultdict

from hangwatch.model import Finding, LogEvent, RuleConfig, Severity, Snapshot

_NUM_RE = re.compile(r"0x[0-9a-fA-F]+|\b[0-9a-fA-F]{8,}\b|\b\d+\b")
_ERROR_RE = re.compile(
    r"error|fail|fatal|segv|sigsegv|abort|timeout|deadline|miss",
    re.IGNORECASE,
)
_MAX_EVIDENCE_LINES = 3
_TITLE_MAX_LEN = 80


def normalise_message(message: str) -> str:
    """Replace hex pointers and decimal numbers with ``<N>`` for grouping."""
    return _NUM_RE.sub("<N>", message).strip()


def _severity_for_group(count: int, is_error: bool, repeat_threshold: int) -> Severity:
    """Assign ``medium`` to repeated error-like messages, otherwise ``low``."""
    if is_error and count >= repeat_threshold:
        return "medium"
    return "low"


def _make_log_finding(
    bufset: str,
    norm_msg: str,
    events: list[LogEvent],
    is_error: bool,
    repeat_threshold: int,
) -> Finding:
    """Build a :class:`Finding` for a grouped slog2 anomaly."""
    count = len(events)
    severity = _severity_for_group(count, is_error, repeat_threshold)
    short_msg = norm_msg if len(norm_msg) <= _TITLE_MAX_LEN else f"{norm_msg[:77]}..."
    kind = (
        "Repeated error/deadline log"
        if (is_error and count >= repeat_threshold)
        else ("Error-like log" if is_error else "Repeated log burst")
    )
    pids = sorted({event.pid for event in events if event.pid is not None})
    evidence = [event.raw_line for event in events[-_MAX_EVIDENCE_LINES:]]
    return Finding(
        rule_id="log_anomaly",
        severity=severity,
        title=f"{kind} ({count}x in {bufset}): {short_msg}",
        evidence=evidence,
        explanation=(
            f"Buffer set '{bufset}' emitted this message pattern {count} time(s) between "
            f"{events[0].timestamp} and {events[-1].timestamp}."
        ),
        fix=(
            "Inspect the emitting component's error handling and scheduling latency; "
            "rate-limit noisy slog2f() calls if the repetition is benign."
        ),
        pids=pids,
    )


def check_logs(snapshot: Snapshot, config: RuleConfig) -> list[Finding]:
    """Detect repeated slog2 message patterns and error/deadline-like log lines."""
    live_pids = {thread.pid for thread in snapshot.threads}
    filter_live = bool(live_pids) and not config.include_all
    grouped: dict[tuple[str, str], list[LogEvent]] = defaultdict(list)
    for event in snapshot.logs:
        if not event.message:
            continue
        if filter_live and event.pid not in live_pids:
            continue
        key = (event.bufset, normalise_message(event.message))
        grouped[key].append(event)

    findings: list[Finding] = []
    for (bufset, norm_msg), events in grouped.items():
        is_error = bool(_ERROR_RE.search(norm_msg))
        if len(events) >= config.log_repeat_threshold or is_error:
            findings.append(
                _make_log_finding(bufset, norm_msg, events, is_error, config.log_repeat_threshold)
            )
    return findings
