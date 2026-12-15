"""Tests for LLM explanation module using fake/mocked providers (no network)."""

from __future__ import annotations

import json
import sys
import types
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest

from hangwatch.collect import load_snapshot
from hangwatch.explain import (
    SYSTEM_PROMPT,
    _timeout_seconds,
    build_offline_summary,
    build_user_prompt,
    explain_findings,
)
from hangwatch.model import Snapshot
from hangwatch.rules import run_all

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
MAX_PROMPT_BYTES = 8000


def test_offline_and_no_key_modes() -> None:
    """Offline flag or empty env returns deterministic offline summary."""
    snapshot = load_snapshot(DEMO_DIR)
    findings = run_all(snapshot)

    mode, text = explain_findings(snapshot, findings, offline=True)
    assert mode == "offline"
    assert "1. Incident Summary" in text
    assert "2. Root Cause" in text
    assert "3. Ordered Fix Plan" in text
    assert "4. What To Capture Next If Unsure" in text
    assert "IPC deadlock cycle" in text

    mode_no_key, text_no_key = explain_findings(snapshot, findings, offline=False, env={})
    assert mode_no_key == "offline"
    assert "IPC deadlock cycle" in text_no_key

    assert "No hangs, deadlocks, or thread starvation" in build_offline_summary([])


def test_prompt_stays_within_8kb_budget() -> None:
    """User prompt trims context so payload stays within 8 KB."""
    snapshot = load_snapshot(DEMO_DIR)
    findings = run_all(snapshot)
    prompt = build_user_prompt(snapshot, findings)
    assert len(prompt.encode("utf-8")) <= MAX_PROMPT_BYTES
    assert "deadlock" in prompt


def test_fake_provider_success_and_error_fallback() -> None:
    """Fake provider returns online explanation; errors fall back safely."""
    snapshot = load_snapshot(DEMO_DIR)
    findings = run_all(snapshot)
    captured: dict[str, str] = {}

    def fake_ok(system: str, user: str) -> str:
        captured["system"] = system
        captured["user"] = user
        return "1. Deadlock detected. 2. Fix with MsgSendPulse."

    mode, text = explain_findings(snapshot, findings, provider=fake_ok)
    assert mode == "online"
    assert "MsgSendPulse" in text
    assert captured["system"] == SYSTEM_PROMPT

    def fake_fail(system: str, user: str) -> str:
        del system, user
        msg = "connection timed out"
        raise OSError(msg)

    mode_err, text_err = explain_findings(snapshot, findings, provider=fake_fail)
    assert mode_err == "offline"
    assert "Warning:" in text_err
    assert "IPC deadlock cycle" in text_err


def test_openai_compatible_provider_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """OpenAI-compatible endpoint works with mocked urllib response."""
    snapshot = load_snapshot(DEMO_DIR)
    findings = run_all(snapshot)

    class _FakeResp:
        def __init__(self, body: bytes) -> None:
            self._buf = BytesIO(body)

        def read(self) -> bytes:
            return self._buf.read()

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    payload = json.dumps({"choices": [{"message": {"content": "OpenAI root cause"}}]}).encode()
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=20: _FakeResp(payload))

    env = {
        "HANGWATCH_LLM": "openai",
        "OPENAI_API_KEY": "test-key",
        "OPENAI_BASE_URL": "http://localhost:9999/v1",
        "HANGWATCH_MODEL": "local-qwen",
    }
    mode, text = explain_findings(snapshot, findings, env=env)
    assert mode == "online"
    assert text == "OpenAI root cause"


def test_gemini_provider_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Gemini provider invokes google.genai.Client and returns response text."""
    snapshot = load_snapshot(DEMO_DIR)
    findings = run_all(snapshot)

    class _FakeModels:
        def generate_content(self, model: str, contents: str) -> Any:
            assert model == "gemini-2.5-flash"
            assert "QNX Neutrino 8.0" in contents
            return types.SimpleNamespace(text="Gemini QNX analysis")

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            assert api_key == "fake-gemini-key"
            self.models = _FakeModels()

    fake_google = types.ModuleType("google")
    fake_genai = types.ModuleType("google.genai")
    monkeypatch.setattr(fake_genai, "Client", _FakeClient, raising=False)
    monkeypatch.setattr(fake_google, "genai", fake_genai, raising=False)
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    mode, text = explain_findings(snapshot, findings, env={"GEMINI_API_KEY": "fake-gemini-key"})
    assert mode == "online"
    assert text == "Gemini QNX analysis"

    mode_empty, text_empty = explain_findings(
        Snapshot(source="empty"),
        [],
        env={"GEMINI_API_KEY": "fake-gemini-key"},
    )
    assert mode_empty == "offline"
    assert "No hangs, deadlocks, or thread starvation" in text_empty


DEFAULT_TIMEOUT_S = 20.0
LOCAL_MODEL_TIMEOUT_S = 300.0


def test_llm_timeout_env_override() -> None:
    assert _timeout_seconds({}) == DEFAULT_TIMEOUT_S
    assert _timeout_seconds({"HANGWATCH_LLM_TIMEOUT": "300"}) == LOCAL_MODEL_TIMEOUT_S
    assert _timeout_seconds({"HANGWATCH_LLM_TIMEOUT": "abc"}) == DEFAULT_TIMEOUT_S
    assert _timeout_seconds({"HANGWATCH_LLM_TIMEOUT": "-5"}) == DEFAULT_TIMEOUT_S
