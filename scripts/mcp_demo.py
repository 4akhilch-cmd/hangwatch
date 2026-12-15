"""End-to-end stdio JSON-RPC 2.0 demo of a coding agent fixing a QNX hang via ``hangwatch mcp``."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _hangwatch_bin() -> str:
    """Resolve the ``hangwatch`` console script next to the active Python interpreter."""
    suffix = ".exe" if os.name == "nt" else ""
    cand = Path(sys.executable).parent / f"hangwatch{suffix}"
    return str(cand) if cand.is_file() else "hangwatch"


def _rpc(proc: subprocess.Popen[str], req_id: int, method: str, params: dict[str, Any]) -> Any:
    """Send one JSON-RPC 2.0 request to ``hangwatch mcp`` and parse its reply."""
    assert proc.stdin is not None and proc.stdout is not None
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    return json.loads(line)


def _extract_mutex_patch(src_path: Path) -> str:
    """Return a unified-style diff showing the bug vs. HANGWATCH_FIXED branch in mutex_demo.c."""
    lines = src_path.read_text(encoding="utf-8").splitlines()
    bug_line = next((i + 1, s.strip()) for i, s in enumerate(lines) if "BUG: reverse order" in s)
    fix_line = next((i + 1, s.strip()) for i, s in enumerate(lines) if "FIX: same global" in s)
    return (
        f"--- target/src/mutex_demo.c (bug, line {bug_line[0]})\n"
        f"+++ target/src/mutex_demo.c (-DHANGWATCH_FIXED, line {fix_line[0]})\n"
        f"-    {bug_line[1]}\n"
        f"+    {fix_line[1]}"
    )


def run_demo() -> str:
    """Run the full initialize -> tools/list -> analyze -> lint -> patch -> verify MCP loop."""
    proc = subprocess.Popen(
        [_hangwatch_bin(), "mcp"],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    out: list[str] = []
    try:
        init = _rpc(proc, 1, "initialize", {})
        info = init["result"]["serverInfo"]
        out.append(f"1. initialize -> {info['name']} v{info['version']}")

        tools = _rpc(proc, 2, "tools/list", {})["result"]["tools"]
        out.append(f"2. tools/list -> {', '.join(t['name'] for t in tools)}")

        an_raw = _rpc(
            proc,
            3,
            "tools/call",
            {"name": "analyze", "arguments": {"folder": "samples/incident_bugs"}},
        )
        an = json.loads(an_raw["result"]["content"][0]["text"])
        mutex = next(f for f in an["findings"] if f["rule_id"] == "mutex_deadlock")
        out.append(f"3. analyze(samples/incident_bugs) -> {an['verdict']}")
        out.append(f"   mutex finding: {mutex['title']}")
        out.append(f"   fix: {mutex['fix']}")

        lt_raw = _rpc(
            proc,
            4,
            "tools/call",
            {"name": "lint", "arguments": {"paths": ["target/src/mutex_demo.c"]}},
        )
        lt = json.loads(lt_raw["result"]["content"][0]["text"])
        lf = lt["findings"][0]
        out.append(
            f"4. lint(target/src/mutex_demo.c) -> {lf['rule_id']} at line {lf['line']}: "
            f"{lf['message']}"
        )

        out.append("5. patch (target/src/mutex_demo.c):")
        out.append(_extract_mutex_patch(ROOT / "target" / "src" / "mutex_demo.c"))

        vf_raw = _rpc(
            proc,
            5,
            "tools/call",
            {
                "name": "verify",
                "arguments": {
                    "before": "samples/incident_bugs",
                    "after": "samples/incident_fixed",
                },
            },
        )
        vf = json.loads(vf_raw["result"]["content"][0]["text"])
        fixed = [r["rule_id"] for r in vf["rows"] if r["status"] == "fixed"]
        out.append(
            f"6. verify(incident_bugs -> incident_fixed) -> "
            f"{'PASS' if vf['passed'] else 'FAIL'} (fixed: {', '.join(fixed)})"
        )
    finally:
        if proc.stdin:
            proc.stdin.close()
        proc.wait(timeout=10)
    return "\n".join(out)


def main() -> int:
    """Run the MCP agent demo and print the transcript."""
    print(run_demo())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
