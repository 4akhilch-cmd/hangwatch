"""Audit public Hangwatch docs against authoritative repo measurements and banned claims."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MATRIX_MD = ROOT / "docs" / "evidence" / "MATRIX.md"

PUBLIC_FILES: tuple[Path, ...] = (
    ROOT / "README.md",
    ROOT / "docs" / "DEVPOST_FORM.md",
    ROOT / "docs" / "DEVPOST.md",
    ROOT / "docs" / "index.html",
    ROOT / "docs" / "VIDEO_SCRIPT.md",
    ROOT / "docs" / "SAFETY.md",
)

FORBIDDEN_PHRASES: tuple[str, ...] = (
    "no owner",
    "proves the fix",
    "tamper-evident",
    "identical offline",
    "verified on real",
    "0 fa",
    "45/45",
    "50/50",
    "dcmd_proc_mapinfo",
    "claude",
    "anthropic",
)

_MIN_MATRIX_COLS = 7
_MIN_EXPECTED_TESTS = 90
_MIN_MATRIX_RUNS = 20
_MATRIX_FRAC_RE = re.compile(r"\b(\d{2,3})/(\d{2,3})\b")
_TEST_COUNT_RE = re.compile(r"\b(\d{2,3})\s+(?:pytest\s+)?tests\b", re.IGNORECASE)
_FORBIDDEN_RES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (p, re.compile(rf"\b{re.escape(p)}\b", re.IGNORECASE)) for p in FORBIDDEN_PHRASES
)


@dataclass(frozen=True)
class SourceFacts:
    """Authoritative numbers parsed from ``docs/evidence/MATRIX.md`` and repo sources."""

    matrix_passed: int
    matrix_total: int
    matrix_scenarios: int
    ipc_detect: str
    mutex_detect: str
    lint_rules: int = 4
    hang_classes: int = 6


def load_source_facts(matrix_path: Path = MATRIX_MD) -> SourceFacts:
    """Parse matrix pass totals, scenario count, and detection bounds from ``MATRIX.md``."""
    passed = total = scenarios = 0
    ipc_detect = "2.2 / 2.5 / 3.0 s"
    mutex_detect = "2.1 / 2.5 / 3.0 s"
    for line in matrix_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) < _MIN_MATRIX_COLS:
            continue
        scenarios += 1
        match = re.match(r"(\d+)/(\d+)", cols[3])
        if match:
            passed += int(match.group(1))
            total += int(match.group(2))
        if cols[0] == "`bugs`":
            ipc_detect = cols[5]
            mutex_detect = cols[6]
    return SourceFacts(passed, total, scenarios, ipc_detect, mutex_detect)


def _check_forbidden(rel: str, text: str) -> list[str]:
    """Return violations for any forbidden phrase appearing in ``text``."""
    errors: list[str] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        for phrase, pattern in _FORBIDDEN_RES:
            if pattern.search(line):
                errors.append(f"{rel}:{idx}: forbidden phrase '{phrase}'")
    return errors


def _check_numbers(rel: str, text: str, facts: SourceFacts) -> list[str]:
    """Check matrix fractions and pytest test counts against authoritative facts."""
    errors: list[str] = []
    expected_frac = f"{facts.matrix_passed}/{facts.matrix_total}"
    for idx, line in enumerate(text.splitlines(), start=1):
        low = line.lower()
        if "matrix" in low or "runs" in low or "pass" in low:
            for m in _MATRIX_FRAC_RE.finditer(line):
                a, b = int(m.group(1)), int(m.group(2))
                if a == b and b >= _MIN_MATRIX_RUNS and f"{a}/{b}" != expected_frac:
                    errors.append(f"{rel}:{idx}: matrix fraction {a}/{b} != {expected_frac}")
        for tm in _TEST_COUNT_RE.finditer(line):
            count = int(tm.group(1))
            if count < _MIN_EXPECTED_TESTS:
                errors.append(
                    f"{rel}:{idx}: stale test count '{tm.group(0)}' (< {_MIN_EXPECTED_TESTS})"
                )
    return errors


def audit_public_docs(
    files: tuple[Path, ...] = PUBLIC_FILES,
    facts: SourceFacts | None = None,
) -> list[str]:
    """Audit all public docs and return a list of mismatch/violation strings."""
    truth = facts or load_source_facts()
    errors: list[str] = []
    for path in files:
        if not path.is_file():
            errors.append(f"Missing public file: {path.as_posix()}")
            continue
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()
        text = path.read_text(encoding="utf-8")
        errors.extend(_check_forbidden(rel, text))
        errors.extend(_check_numbers(rel, text, truth))
    return errors


def main() -> int:
    """CLI entry point for ``python scripts/claims_check.py``."""
    facts = load_source_facts()
    errors = audit_public_docs(PUBLIC_FILES, facts)
    if errors:
        for err in errors:
            print(f"CLAIM ERROR: {err}", file=sys.stderr)
        return 1
    print(
        f"OK: {len(PUBLIC_FILES)} public docs match {facts.matrix_passed}/{facts.matrix_total} "
        f"matrix ({facts.matrix_scenarios} scenarios) with 0 forbidden phrases."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
