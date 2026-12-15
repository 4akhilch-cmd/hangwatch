"""Static mutex hang-prediction rules HW-L001 and HW-L002 for QNX C source files."""

from __future__ import annotations

import re
from dataclasses import dataclass

from hangwatch.lint.model import CFunction, LintFinding, PreprocessedFile

_LOCK_RE = re.compile(
    r"\bpthread_mutex_lock\s*\(\s*&?\s*([A-Za-z_]\w*(?:->|\.)?[A-Za-z0-9_]*)\s*\)"
)
_UNLOCK_RE = re.compile(
    r"\bpthread_mutex_unlock\s*\(\s*&?\s*([A-Za-z_]\w*(?:->|\.)?[A-Za-z0-9_]*)\s*\)"
)
_RETURN_RE = re.compile(r"\breturn\b")
_CALL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(([^()]*)\)")


@dataclass(frozen=True)
class _LockEdge:
    """Directed lock acquisition edge ``src -> dst`` observed at ``file:line``."""

    src: str
    dst: str
    file: str
    line: int
    function: str


def _norm_lock(expr: str) -> str:
    """Normalize a mutex argument expression like ``&cfg_lock`` to ``cfg_lock``."""
    return expr.strip().lstrip("&").strip()


def _scan_function_locks(func: CFunction) -> tuple[list[_LockEdge], list[tuple[int, str]]]:
    """Return lock-order edges and ``(line, lock)`` return-while-holding violations in ``func``."""
    held: list[str] = []
    edges: list[_LockEdge] = []
    leaked_returns: list[tuple[int, str]] = []
    for line_no, line in func.body_lines:
        events: list[tuple[int, str, str]] = [
            *((m.start(), "lock", _norm_lock(m.group(1))) for m in _LOCK_RE.finditer(line)),
            *((m.start(), "unlock", _norm_lock(m.group(1))) for m in _UNLOCK_RE.finditer(line)),
            *((m.start(), "ret", "") for m in _RETURN_RE.finditer(line)),
        ]
        events.sort(key=lambda item: item[0])
        for _, kind, lock in events:
            if kind == "lock":
                edges.extend(
                    _LockEdge(prev, lock, func.file, line_no, func.name)
                    for prev in held
                    if prev != lock
                )
                if lock not in held:
                    held.append(lock)
            elif kind == "unlock" and lock in held:
                held.remove(lock)
            elif kind == "ret" and held:
                leaked_returns.extend((line_no, name) for name in held)
    return edges, leaked_returns


def _collect_helper_param_edges(
    files: list[PreprocessedFile],
) -> dict[str, list[tuple[int, int]]]:
    """Map helper function name to ``(param_i, param_j)`` lock-order pairs acquired inside it."""
    helpers: dict[str, list[tuple[int, int]]] = {}
    for pfile in files:
        for func in pfile.functions:
            if not func.params:
                continue
            param_idx = {name: i for i, name in enumerate(func.params)}
            raw_edges, _ = _scan_function_locks(func)
            pairs = [
                (param_idx[e.src], param_idx[e.dst])
                for e in raw_edges
                if e.src in param_idx and e.dst in param_idx
            ]
            if pairs:
                helpers[func.name] = pairs
    return helpers


def _collect_all_lock_edges(files: list[PreprocessedFile]) -> list[_LockEdge]:
    """Collect direct and 1-level helper-call lock-order edges across all parsed files."""
    helpers = _collect_helper_param_edges(files)
    edges: list[_LockEdge] = []
    for pfile in files:
        for func in pfile.functions:
            param_set = set(func.params)
            direct, _ = _scan_function_locks(func)
            edges.extend(e for e in direct if e.src not in param_set and e.dst not in param_set)
            for line_no, line in func.body_lines:
                for call in _CALL_RE.finditer(line):
                    pairs = helpers.get(call.group(1))
                    if not pairs:
                        continue
                    args = [_norm_lock(a) for a in call.group(2).split(",")]
                    for i, j in pairs:
                        if i < len(args) and j < len(args) and args[i] and args[j]:
                            edges.append(_LockEdge(args[i], args[j], func.file, line_no, func.name))
    return edges


def check_lock_order(files: list[PreprocessedFile]) -> list[LintFinding]:
    """HW-L001: detect circular lock acquisition order across functions and 1-level helpers."""
    by_pair: dict[tuple[str, str], _LockEdge] = {}
    for edge in _collect_all_lock_edges(files):
        by_pair.setdefault((edge.src, edge.dst), edge)

    findings: list[LintFinding] = []
    seen_cycles: set[tuple[str, str]] = set()
    for (src, dst), e1 in sorted(by_pair.items()):
        pair_key = (min(src, dst), max(src, dst))
        if (dst, src) not in by_pair or pair_key in seen_cycles:
            continue
        seen_cycles.add(pair_key)
        e2 = by_pair[(dst, src)]
        first, second = (e1, e2) if e2.line >= e1.line else (e2, e1)
        findings.append(
            LintFinding(
                rule_id="HW-L001",
                severity="error",
                file=second.file,
                line=second.line,
                message=(
                    f"Lock-order inversion between {pair_key[0]} and {pair_key[1]}: "
                    f"{first.src} -> {first.dst} at {first.file}:{first.line} ({first.function}) "
                    f"vs {second.src} -> {second.dst} at {second.file}:{second.line} "
                    f"({second.function})."
                ),
                fix=(
                    f"Enforce one global lock order across all threads: take {pair_key[0]} "
                    f"before {pair_key[1]} at both call sites."
                ),
                symbols=[pair_key[0], pair_key[1]],
                function=second.function,
            )
        )
    return findings


def check_return_holding_mutex(files: list[PreprocessedFile]) -> list[LintFinding]:
    """HW-L002: detect ``return`` statements reached while holding a pthread mutex.

    One finding per return site, naming every lock still held there.
    """
    findings: list[LintFinding] = []
    for pfile in files:
        for func in pfile.functions:
            _, leaked = _scan_function_locks(func)
            by_line: dict[int, list[str]] = {}
            for line_no, lock in leaked:
                by_line.setdefault(line_no, []).append(lock)
            findings.extend(_return_finding(func, line, locks) for line, locks in by_line.items())
    return findings


def _return_finding(func: CFunction, line_no: int, locks: list[str]) -> LintFinding:
    names = ", ".join(f"'{lock}'" for lock in locks)
    noun = "mutex" if len(locks) == 1 else "mutexes"
    return LintFinding(
        rule_id="HW-L002",
        severity="error",
        file=func.file,
        line=line_no,
        message=(
            f"Function {func.name}() returns while holding {noun} {names}: "
            "orphaned mutex if this thread exits here."
        ),
        fix=(
            f"Unlock {names} before returning (e.g. jump to a shared cleanup label), or use "
            "pthread_mutexattr_setrobust() if a thread may exit unexpectedly while holding a lock."
        ),
        symbols=list(locks),
        function=func.name,
    )
