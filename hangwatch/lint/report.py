"""Runner, SARIF 2.1.0 export, predict->catch->prove linker, and CLI renderer for ``lint``."""

from __future__ import annotations

import importlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from hangwatch.collect import load_snapshot
from hangwatch.lint.ipc_rules import (
    check_fixed_priority_channel,
    check_send_before_receive,
)
from hangwatch.lint.model import LintFinding, LintOptions, PreprocessedFile
from hangwatch.lint.preproc import preprocess_c
from hangwatch.lint.rules import check_lock_order, check_return_holding_mutex
from hangwatch.model import Finding, RuleConfig
from hangwatch.rules import run_all
from hangwatch.verify import verify_folders

_LINT_TO_LIVE_RULE: dict[str, str] = {
    "HW-L001": "mutex_deadlock",
    "HW-L002": "orphaned_mutex",
    "HW-L003": "deadlock",
    "HW-L004": "priority_inversion",
}
_RULE_META: dict[str, tuple[str, str]] = {
    "HW-L001": ("Lock-order inversion", "Circular pthread_mutex_lock acquisition order."),
    "HW-L002": ("Return holding mutex", "Return statement reached while holding a mutex."),
    "HW-L003": ("Send before receive", "MsgSend called before MsgReceive with no server thread."),
    "HW-L004": ("Fixed-priority channel", "ChannelCreate disables QNX priority inheritance."),
}


def lint_source(file_path: str, text: str, defines: set[str] | None = None) -> list[LintFinding]:
    """Run all static hang-prediction rules on one in-memory C source string."""
    parsed = [preprocess_c(file_path, text, defines=defines)]
    return _run_rules(parsed)


def _run_rules(parsed: list[PreprocessedFile]) -> list[LintFinding]:
    """Run all 4 lint rules across preprocessed files and sort deterministically."""
    findings = [
        *check_lock_order(parsed),
        *check_return_holding_mutex(parsed),
        *check_send_before_receive(parsed),
        *check_fixed_priority_channel(parsed),
    ]
    sev_rank = {"error": 0, "warning": 1}
    findings.sort(key=lambda f: (sev_rank[f.severity], f.file, f.line, f.rule_id))
    return findings


def _expand_c_paths(paths: list[Path]) -> list[Path]:
    """Expand directories into sorted ``*.c``/``*.h`` files while keeping explicit files."""
    out: list[Path] = []
    for path in paths:
        if path.is_dir():
            out.extend(sorted(p for p in path.rglob("*.c") if p.is_file()))
        elif path.is_file():
            out.append(path)
    return out


def lint_files(paths: list[Path], defines: list[str] | None = None) -> list[LintFinding]:
    """Preprocess and lint one or more C files/directories."""
    define_set = set(defines or [])
    parsed = [
        preprocess_c(p.as_posix(), p.read_text(encoding="utf-8", errors="replace"), define_set)
        for p in _expand_c_paths(paths)
    ]
    return _run_rules(parsed)


def render_lint_sarif(findings: list[LintFinding]) -> dict[str, Any]:
    """Render static lint findings as a SARIF 2.1.0 document with exact file + line locations."""
    rules = [
        {
            "id": rid,
            "name": name,
            "shortDescription": {"text": desc},
        }
        for rid, (name, desc) in sorted(_RULE_META.items())
    ]
    results = [
        {
            "ruleId": f.rule_id,
            "level": "error" if f.severity == "error" else "warning",
            "message": {"text": f"{f.message} Fix: {f.fix}"},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": f.file.replace("\\", "/")},
                        "region": {"startLine": max(1, f.line)},
                    }
                }
            ],
        }
        for f in findings
    ]
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "hangwatch lint", "rules": rules}},
                "results": results,
            }
        ],
    }


def _match_live_finding(lint_f: LintFinding, live: list[Finding]) -> Finding | None:
    """Find the live Hangwatch finding corresponding to ``lint_f`` by rule, symbol, or basename."""
    target_rule = _LINT_TO_LIVE_RULE.get(lint_f.rule_id)
    if target_rule is None:
        return None
    stem = Path(lint_f.file).stem
    for cand in live:
        if cand.rule_id != target_rule:
            continue
        blob = f"{cand.title} {' '.join(cand.evidence)} {cand.explanation}"
        if any(sym in blob for sym in lint_f.symbols) or stem in blob:
            return cand
    return None


def render_chain_lines(
    findings: list[LintFinding],
    capture_dir: Path,
    fixed_dir: Path | None = None,
) -> list[str]:
    """Link each lint prediction to its live hangwatchd confirmation and optional verify fix."""
    live = run_all(load_snapshot(capture_dir), RuleConfig())
    fixed_rules: set[str] = set()
    if fixed_dir is not None:
        vresult = verify_folders(capture_dir, fixed_dir)
        fixed_rules = {r.rule_id for r in vresult.rows if r.status == "fixed"}
    lines: list[str] = []
    for lf in findings:
        matched = _match_live_finding(lf, live)
        if matched is None:
            continue
        loc = f"{Path(lf.file).name}:{lf.line}"
        detail = matched.persistence or matched.severity
        if "seen in " in matched.daemon_note:
            scans = matched.daemon_note.split("seen in ", 1)[1].split(" ", 1)[0]
            detail = f"seen in {scans} scans"
        chain = f"PREDICTED by lint at {loc}  ->  CONFIRMED live by hangwatchd ({detail})"
        if fixed_dir is not None and matched.rule_id in fixed_rules:
            chain += "  ->  FIXED (verify)"
        lines.append(chain)
    return lines


def run_lint_cli(opts: LintOptions) -> int:
    """Execute ``hangwatch lint`` CLI workflow; return exit code 2 on error findings else 0."""
    findings = lint_files(opts.paths, opts.defines)
    console_mod: Any = importlib.import_module("rich.console")
    table_mod: Any = importlib.import_module("rich.table")
    console = console_mod.Console()
    if not findings:
        console.print("[bold green]hangwatch lint: 0 findings (clean).[/bold green]")
    else:
        table = table_mod.Table(title=f"Hangwatch Lint ({len(findings)} finding(s))", expand=True)
        table.add_column("Rule", width=8, no_wrap=True)
        table.add_column("Level", width=8, no_wrap=True)
        table.add_column("Location", width=26, no_wrap=True)
        table.add_column("Message", ratio=1)
        for f in findings:
            loc = f"{Path(f.file).name}:{f.line}"
            table.add_row(f.rule_id, f.severity.upper(), loc, f"{f.message}\nFix: {f.fix}")
        console.print(table)
    if opts.capture is not None:
        for chain in render_chain_lines(findings, opts.capture, opts.fixed):
            console.print(f"[bold cyan]{chain}[/bold cyan]")
    if opts.sarif_out is not None:
        opts.sarif_out.parent.mkdir(parents=True, exist_ok=True)
        opts.sarif_out.write_text(
            json.dumps(render_lint_sarif(findings), indent=2), encoding="utf-8"
        )
    if opts.json_out is not None:
        opts.json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {"findings": [asdict(f) for f in findings]}
        opts.json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return 2 if any(f.severity == "error" for f in findings) else 0
