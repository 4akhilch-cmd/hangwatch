"""Data models for the Hangwatch C static hang predictor (``hangwatch lint``)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

LintSeverity = Literal["error", "warning"]


@dataclass(frozen=True)
class LintFinding:
    """Single static hang prediction emitted by ``hangwatch lint``."""

    rule_id: str
    severity: LintSeverity
    file: str
    line: int
    message: str
    fix: str
    symbols: list[str] = field(default_factory=list)
    function: str = ""


@dataclass(frozen=True)
class CFunction:
    """Top-level C function parsed from preprocessed source lines."""

    file: str
    name: str
    params: list[str]
    start_line: int
    body_lines: list[tuple[int, str]]


@dataclass(frozen=True)
class PreprocessedFile:
    """Preprocessed C translation unit preserving original 1-based line numbers."""

    file: str
    lines: list[str]
    macros: dict[str, str]
    functions: list[CFunction]


@dataclass(frozen=True)
class LintOptions:
    """Options controlling a ``hangwatch lint`` run."""

    paths: list[Path]
    defines: list[str] = field(default_factory=list)
    sarif_out: Path | None = None
    json_out: Path | None = None
    capture: Path | None = None
    fixed: Path | None = None
