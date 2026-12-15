"""LLM-assisted incident explanation with Gemini, OpenAI-compatible, and offline fallback."""

from __future__ import annotations

import importlib
import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from hangwatch.model import Finding, Snapshot

SYSTEM_PROMPT = (
    "You are a QNX Neutrino 8.0 real-time systems expert. Key QNX 8.0 facts: "
    "(a) Adaptive Partitioning is discontinued in QNX 8.0 — never recommend it; "
    "(b) priority inheritance is enabled by default on pthread mutexes and IPC message passing; "
    "(c) MsgSend() blocks in SEND state until the server calls MsgReceive(), and then blocks "
    "in REPLY state until the server calls MsgReply(). "
    "Analyze all findings, blame chains, and persistence below and respond with exactly four "
    "sections: (1) Incident Summary (one paragraph for an engineering manager), "
    "(2) Root Cause (the single underlying cause linking the findings), "
    "(3) Ordered Fix Plan (numbered steps with exact C/QNX API calls or buildfile lines), "
    "and (4) What To Capture Next If Unsure (e.g. a tracelogger run)."
)

_DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
_DEFAULT_OPENAI_BASE = "https://api.openai.com/v1"
_DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
_MAX_PROMPT_BYTES = 8000
_MAX_SLOG_LINES = 30
_HTTP_TIMEOUT_SEC = 20

ProviderFn = Callable[[str, str], str]


def build_offline_summary(findings: list[Finding]) -> str:
    """Compose a deterministic 4-section incident report directly from rule findings."""
    if not findings:
        return (
            "1. Incident Summary\n"
            "No hangs, deadlocks, or thread starvation were detected in this QNX 8.0 snapshot.\n\n"
            "2. Root Cause\nNone — all monitored processes and threads appear healthy.\n\n"
            "3. Ordered Fix Plan\nNo action required.\n\n"
            "4. What To Capture Next If Unsure\n"
            "If intermittent latency is still suspected, capture a 5-second kernel trace with "
            "`tracelogger -s 5 -f /tmp/trace.kev` and inspect with QNX System Profiler."
        )
    top = findings[0]
    severe_count = sum(1 for f in findings if f.severity in {"critical", "high"})
    blockers = sorted({f.root_blocker for f in findings if f.root_blocker})
    root_text = "; ".join(blockers) if blockers else f"{top.title} ({top.explanation})"
    fixes = "\n".join(
        f"  {idx}. [{f.severity.upper()}] {f.title}: {f.fix}"
        for idx, f in enumerate(findings[:5], start=1)
    )
    return (
        "1. Incident Summary\n"
        f"Hangwatch detected {len(findings)} finding(s) ({severe_count} critical/high) on the "
        f"QNX 8.0 target, led by '{top.title}'. Immediate remediation is required before release "
        "to restore real-time determinism and IPC responsiveness.\n\n"
        "2. Root Cause\n"
        f"{root_text}\n\n"
        "3. Ordered Fix Plan\n"
        f"{fixes}\n\n"
        "4. What To Capture Next If Unsure\n"
        "Capture a 5-second kernel event trace (`tracelogger -s 5 -f /tmp/trace.kev`) alongside "
        "a multi-poll `hangwatch watch --host <IP>` run to confirm lock/IPC ordering and "
        "CPU scheduling timelines."
    )


def build_user_prompt(snapshot: Snapshot, findings: list[Finding]) -> str:
    """Build a compact prompt (<= 8 KB) with findings, blame chains, persistence, and context."""
    involved_pids = {pid for finding in findings for pid in finding.pids}
    thread_rows = [t.raw_line for t in snapshot.threads if t.pid in involved_pids]
    relevant_logs = [
        ev.raw_line
        for ev in snapshot.logs
        if (ev.pid in involved_pids) or ("deadline" in ev.message.lower())
    ][-1 * _MAX_SLOG_LINES :]
    payload = {
        "target": {
            "release": snapshot.info.release,
            "cpu": snapshot.info.cpu,
            "ncpus": snapshot.ncpus,
        },
        "findings": [asdict(finding) for finding in findings],
        "blame_chains": [
            {"rule_id": f.rule_id, "root_blocker": f.root_blocker, "persistence": f.persistence}
            for f in findings
            if f.root_blocker or f.persistence
        ],
        "involved_threads": thread_rows,
        "recent_logs": relevant_logs,
    }
    text = json.dumps(payload, indent=2)
    encoded = text.encode("utf-8")
    if len(encoded) <= _MAX_PROMPT_BYTES:
        return text
    return encoded[: _MAX_PROMPT_BYTES - 24].decode("utf-8", errors="ignore") + "\n...[truncated]"


def _resolve_provider_name(env: dict[str, str]) -> str:
    """Determine active LLM provider name from environment variables."""
    explicit = env.get("HANGWATCH_LLM", "").strip().lower()
    if explicit in {"gemini", "openai", "none"}:
        return explicit
    if env.get("GEMINI_API_KEY"):
        return "gemini"
    if env.get("OPENAI_API_KEY"):
        return "openai"
    return "none"


def _call_gemini(system_prompt: str, user_prompt: str, env: dict[str, str]) -> str:
    """Invoke Gemini via ``google-genai`` (free-tier default ``gemini-2.5-flash``)."""
    api_key = env.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        msg = "GEMINI_API_KEY is not set"
        raise RuntimeError(msg)
    genai: Any = importlib.import_module("google.genai")
    model = env.get("HANGWATCH_MODEL", _DEFAULT_GEMINI_MODEL).strip() or _DEFAULT_GEMINI_MODEL
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=f"{system_prompt}\n\n{user_prompt}",
    )
    text = getattr(response, "text", None)
    if not isinstance(text, str) or not text.strip():
        msg = "Empty response from Gemini"
        raise RuntimeError(msg)
    return text.strip()


def _timeout_seconds(env: dict[str, str]) -> float:
    """HTTP timeout for the LLM call; ``HANGWATCH_LLM_TIMEOUT`` raises it for slow local models."""
    try:
        value = float(env.get("HANGWATCH_LLM_TIMEOUT", _HTTP_TIMEOUT_SEC))
    except ValueError:
        return float(_HTTP_TIMEOUT_SEC)
    return value if value > 0 else float(_HTTP_TIMEOUT_SEC)


def _call_openai_compat(system_prompt: str, user_prompt: str, env: dict[str, str]) -> str:
    """Invoke an OpenAI-compatible ``/chat/completions`` endpoint using stdlib HTTP."""
    api_key = env.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        msg = "OPENAI_API_KEY is not set"
        raise RuntimeError(msg)
    base_url = env.get("OPENAI_BASE_URL", _DEFAULT_OPENAI_BASE).strip().rstrip("/")
    model = env.get("HANGWATCH_MODEL", _DEFAULT_OPENAI_MODEL).strip() or _DEFAULT_OPENAI_MODEL
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    timeout = _timeout_seconds(env)
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        msg = "Empty response from OpenAI-compatible endpoint"
        raise RuntimeError(msg)
    return content.strip()


def _invoke_provider(provider_name: str, user_prompt: str, env: dict[str, str]) -> str:
    """Dispatch to the configured Gemini or OpenAI-compatible provider."""
    if provider_name == "gemini":
        return _call_gemini(SYSTEM_PROMPT, user_prompt, env)
    return _call_openai_compat(SYSTEM_PROMPT, user_prompt, env)


def explain_findings(
    snapshot: Snapshot,
    findings: list[Finding],
    offline: bool = False,
    provider: ProviderFn | None = None,
    env: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Generate a 4-section incident report for ``findings`` and return ``(mode, text)``."""
    offline_text = build_offline_summary(findings)
    if offline or not findings:
        return "offline", offline_text

    user_prompt = build_user_prompt(snapshot, findings)
    active_env = dict(os.environ) if env is None else env
    provider_name = _resolve_provider_name(active_env)
    if provider is None and provider_name == "none":
        return "offline", offline_text

    try:
        if provider is not None:
            return "online", provider(SYSTEM_PROMPT, user_prompt)
        return "online", _invoke_provider(provider_name, user_prompt, active_env)
    except (RuntimeError, ImportError, OSError, urllib.error.URLError, KeyError, ValueError) as exc:
        warning = f"Warning: LLM explanation unavailable ({exc}); falling back to offline summary."
        return "offline", f"{warning}\n\n{offline_text}"
