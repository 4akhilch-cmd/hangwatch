"""Stdlib-only stdio JSON-RPC 2.0 MCP server for Hangwatch."""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any, TextIO

from hangwatch import __version__
from hangwatch.collect import SshTarget, collect_ssh, load_snapshot
from hangwatch.doctor import run_doctor
from hangwatch.explain import explain_findings
from hangwatch.lint import lint_files
from hangwatch.model import Finding, RuleConfig, Snapshot
from hangwatch.report.html import build_verdict
from hangwatch.rules import run_all
from hangwatch.verify import verify_folders

_TOOLS: list[dict[str, Any]] = [
    {
        "name": "snapshot",
        "description": "Collect a live diagnostic snapshot from a QNX 8.0 target over SSH.",
        "inputSchema": {
            "type": "object",
            "properties": {"host": {"type": "string"}, "user": {"type": "string"}},
            "required": ["host"],
        },
    },
    {
        "name": "analyze",
        "description": "Analyze a local capture folder or live QNX host and explain hangs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folder": {"type": "string"},
                "host": {"type": "string"},
                "user": {"type": "string"},
            },
        },
    },
    {
        "name": "explain",
        "description": "Return detailed explanation, root blocker, and fix for a finding_id.",
        "inputSchema": {
            "type": "object",
            "properties": {"finding_id": {"type": "string"}},
            "required": ["finding_id"],
        },
    },
    {
        "name": "verify",
        "description": "Compare BEFORE and AFTER capture folders to verify critical/high fixes.",
        "inputSchema": {
            "type": "object",
            "properties": {"before": {"type": "string"}, "after": {"type": "string"}},
            "required": ["before", "after"],
        },
    },
    {
        "name": "lint",
        "description": "Predict QNX 8.0 deadlocks, orphaned mutexes, and inversions in C code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}},
                "defines": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "doctor",
        "description": "Check QNX 8.0 target readiness (SSH, root, pidin, /dev/hangwatch, slog2).",
        "inputSchema": {
            "type": "object",
            "properties": {"host": {"type": "string"}, "user": {"type": "string"}},
            "required": ["host"],
        },
    },
]


def _ok_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    """Wrap a JSON-RPC 2.0 success response."""
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _err_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    """Wrap a JSON-RPC 2.0 error response."""
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    """Format an MCP tool result payload as JSON text content."""
    return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}


class HangwatchMcpServer:
    """In-process stateful MCP server exposing Hangwatch diagnostic tools."""

    def __init__(self) -> None:
        self._cached_findings: dict[str, Finding] = {}

    def _collect_host(self, host: str, user: str) -> Snapshot:
        """Collect a temporary snapshot over SSH from ``host``."""
        with tempfile.TemporaryDirectory(prefix="hangwatch_mcp_") as tmp_dir:
            return collect_ssh(SshTarget(host=host, user=user), Path(tmp_dir))

    def _tool_snapshot(self, args: dict[str, Any]) -> dict[str, Any]:
        """Execute the ``snapshot`` MCP tool."""
        snap = self._collect_host(str(args["host"]), str(args.get("user", "root")))
        return {
            "source": snap.source,
            "release": snap.info.release,
            "ncpus": snap.ncpus,
            "threads": len(snap.threads),
            "logs": len(snap.logs),
        }

    def _tool_analyze(self, args: dict[str, Any]) -> dict[str, Any]:
        """Execute the ``analyze`` MCP tool and cache findings by ID."""
        if args.get("host"):
            snap = self._collect_host(str(args["host"]), str(args.get("user", "root")))
        elif args.get("folder"):
            snap = load_snapshot(Path(str(args["folder"])))
        else:
            msg = "Provide either 'folder' or 'host'"
            raise ValueError(msg)
        findings = run_all(snap, RuleConfig())
        self._cached_findings = {
            f"{finding.rule_id}:{idx}": finding for idx, finding in enumerate(findings)
        }
        _, incident_report = explain_findings(snap, findings, offline=True)
        return {
            "source": snap.source,
            "verdict": build_verdict(findings),
            "findings": [
                {"finding_id": fid, **asdict(finding)}
                for fid, finding in self._cached_findings.items()
            ],
            "incident_report": incident_report,
        }

    def _tool_explain(self, args: dict[str, Any]) -> dict[str, Any]:
        """Execute the ``explain`` MCP tool for a cached ``finding_id``."""
        finding_id = str(args["finding_id"])
        finding = self._cached_findings.get(finding_id)
        if finding is None:
            finding = next(
                (f for f in self._cached_findings.values() if f.rule_id == finding_id),
                None,
            )
        if finding is None:
            msg = f"Unknown finding_id: {finding_id} (run analyze first)"
            raise KeyError(msg)
        return {"finding_id": finding_id, **asdict(finding)}

    def _tool_verify(self, args: dict[str, Any]) -> dict[str, Any]:
        """Execute the ``verify`` MCP tool."""
        result = verify_folders(Path(str(args["before"])), Path(str(args["after"])))
        return {
            "passed": result.passed,
            "before": result.before_source,
            "after": result.after_source,
            "rows": [asdict(row) for row in result.rows],
        }

    def _tool_lint(self, args: dict[str, Any]) -> dict[str, Any]:
        """Execute the ``lint`` MCP tool to predict QNX 8.0 hangs in C source files."""
        paths = [Path(str(p)) for p in args.get("paths", [])]
        defines = [str(d) for d in args.get("defines", [])]
        findings = lint_files(paths, defines)
        return {"count": len(findings), "findings": [asdict(f) for f in findings]}

    def _tool_doctor(self, args: dict[str, Any]) -> dict[str, Any]:
        """Execute the ``doctor`` MCP tool to check QNX 8.0 target readiness."""
        report = run_doctor(SshTarget(host=str(args["host"]), user=str(args.get("user", "root"))))
        return asdict(report)

    def _dispatch_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Route ``tools/call`` to the matching tool handler."""
        handlers = {
            "snapshot": self._tool_snapshot,
            "analyze": self._tool_analyze,
            "explain": self._tool_explain,
            "verify": self._tool_verify,
            "lint": self._tool_lint,
            "doctor": self._tool_doctor,
        }
        handler = handlers.get(name)
        if handler is None:
            msg = f"Unknown tool: {name}"
            raise KeyError(msg)
        return _tool_result(handler(args))

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """Process one JSON-RPC 2.0 request dict and return a response dict."""
        req_id = request.get("id")
        method = str(request.get("method", ""))
        params = request.get("params") or {}
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            return _ok_response(
                req_id,
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "hangwatch", "version": __version__},
                },
            )
        if method == "tools/list":
            return _ok_response(req_id, {"tools": _TOOLS})
        if method == "tools/call":
            try:
                res = self._dispatch_tool(
                    str(params.get("name", "")), dict(params.get("arguments") or {})
                )
                return _ok_response(req_id, res)
            except (KeyError, ValueError, OSError) as exc:
                return _err_response(req_id, -32602, str(exc))
        return _err_response(req_id, -32601, f"Method not found: {method}")


def serve_stdio(
    in_stream: TextIO | None = None,
    out_stream: TextIO | None = None,
) -> None:
    """Serve JSON-RPC 2.0 MCP requests line-by-line over stdio."""
    reader = in_stream or sys.stdin
    writer = out_stream or sys.stdout
    server = HangwatchMcpServer()
    for raw_line in reader:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp: dict[str, Any] | None = _err_response(None, -32700, f"Parse error: {exc}")
        else:
            resp = server.handle_request(req)
        if resp is not None:
            writer.write(json.dumps(resp) + "\n")
            writer.flush()
