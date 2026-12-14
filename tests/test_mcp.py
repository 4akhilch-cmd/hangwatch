"""Tests for the Hangwatch stdio JSON-RPC 2.0 MCP server."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from hangwatch.mcp import HangwatchMcpServer, serve_stdio

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "samples" / "demo_live"
HEALTHY_DIR = ROOT / "samples" / "healthy"
EXPECTED_TOOL_COUNT = 4
EXPECTED_ERROR_RESPONSES = 3
ERR_PARSE = -32700
ERR_METHOD = -32601
ERR_PARAMS = -32602


def test_mcp_initialize_list_analyze_explain_verify() -> None:
    """In-process MCP server handles initialize, tools/list, analyze, explain, and verify."""
    server = HangwatchMcpServer()
    init_resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "hangwatch"

    list_resp = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    assert len(list_resp["result"]["tools"]) == EXPECTED_TOOL_COUNT

    analyze_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "analyze", "arguments": {"folder": str(DEMO_DIR)}},
        }
    )
    assert analyze_resp is not None
    analyze_data = json.loads(analyze_resp["result"]["content"][0]["text"])
    assert "2 processes are deadlocked" in analyze_data["verdict"]
    assert "1. Incident Summary" in analyze_data["incident_report"]
    first_id = analyze_data["findings"][0]["finding_id"]

    explain_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "explain", "arguments": {"finding_id": first_id}},
        }
    )
    assert explain_resp is not None
    explain_data = json.loads(explain_resp["result"]["content"][0]["text"])
    assert explain_data["finding_id"] == first_id
    assert "root blocker:" in explain_data["explanation"]

    verify_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "verify",
                "arguments": {"before": str(DEMO_DIR), "after": str(HEALTHY_DIR)},
            },
        }
    )
    assert verify_resp is not None
    verify_data = json.loads(verify_resp["result"]["content"][0]["text"])
    assert verify_data["passed"] is True


def test_mcp_stdio_loop_and_error_handling() -> None:
    """serve_stdio handles valid requests, notifications, invalid JSON, and unknown methods."""
    lines = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "not-json",
            json.dumps({"jsonrpc": "2.0", "id": 9, "method": "unknown/method"}),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": "explain", "arguments": {"finding_id": "missing"}},
                }
            ),
        ]
    )
    out = StringIO()
    serve_stdio(StringIO(lines + "\n"), out)
    responses = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
    assert len(responses) == EXPECTED_ERROR_RESPONSES
    assert responses[0]["error"]["code"] == ERR_PARSE
    assert responses[1]["error"]["code"] == ERR_METHOD
    assert responses[2]["error"]["code"] == ERR_PARAMS
