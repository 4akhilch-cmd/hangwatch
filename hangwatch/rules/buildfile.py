"""Buildfile validation rule for ELF DT_NEEDED libraries and executable permissions."""

from __future__ import annotations

from pathlib import Path

from hangwatch.model import BuildEntry, Finding, RuleConfig, Snapshot
from hangwatch.parsers.elf import parse_elf_needed

_VALID_EXEC_MODES = frozenset({0o555, 0o755})
_PERM_MASK = 0o777


def _is_valid_exec_perms(perms: str | None) -> bool:
    """Return True if ``perms`` grants 0555/0755 (octal) or symbolic execute mode."""
    if not perms:
        return False
    try:
        return (int(perms, 8) & _PERM_MASK) in _VALID_EXEC_MODES
    except ValueError:
        return any(("=" in part or "+" in part) and "x" in part for part in perms.split(","))


def _check_missing_libs(snapshot: Snapshot, binaries: list[Path]) -> list[Finding]:
    """Verify every DT_NEEDED library of ``binaries`` exists in ``snapshot.build_entries``."""
    if not binaries or not snapshot.build_entries:
        return []
    present = {Path(entry.image_path).name for entry in snapshot.build_entries}
    findings: list[Finding] = []
    for binary in binaries:
        for lib_name in parse_elf_needed(binary):
            if lib_name in present:
                continue
            findings.append(
                Finding(
                    rule_id="buildfile_missing_lib",
                    severity="high",
                    title=(
                        f"Missing shared library in buildfiles: "
                        f"{lib_name} (needed by {binary.name})"
                    ),
                    evidence=[
                        f"ELF DT_NEEDED: {binary.name} -> {lib_name}",
                        (
                            f"Checked {len(snapshot.build_entries)} buildfile entries; "
                            f"'{lib_name}' absent"
                        ),
                    ],
                    explanation=(
                        f"Binary '{binary.name}' declares DT_NEEDED '{lib_name}', which is not "
                        "included in the provided IFS/system buildfiles. The QNX dynamic linker "
                        "(ldqnx-64.so.2) will fail at startup with 'Could not find library'."
                    ),
                    fix=f"Add 'lib/{lib_name}' to ifs.build or system.build and rebuild the image.",
                )
            )
    return findings


def _is_bin_file_entry(entry: BuildEntry) -> bool:
    """Return True if ``entry`` is a regular file placed under ``bin/``."""
    normalized = entry.image_path.lstrip("/")
    return entry.entry_type == "file" and normalized.startswith("bin/")


def _check_bin_perms(entries: list[BuildEntry]) -> list[Finding]:
    """Flag ``bin/`` file entries that lack ``0555`` or ``0755`` permissions in scope."""
    findings: list[Finding] = []
    for entry in entries:
        if not _is_bin_file_entry(entry):
            continue
        if _is_valid_exec_perms(entry.perms):
            continue
        perms_desc = entry.perms or "none"
        findings.append(
            Finding(
                rule_id="buildfile_perms",
                severity="high",
                title=(
                    f"Non-executable permissions ({perms_desc}) on {entry.image_path} "
                    f"in {entry.source_file}:{entry.line_no}"
                ),
                evidence=[
                    f"{entry.source_file}:{entry.line_no}: {entry.image_path} (perms={perms_desc})"
                ],
                explanation=(
                    f"Buildfile entry '{entry.image_path}' has effective permissions "
                    f"'{perms_desc}' instead of 0555 or 0755, so QNX will refuse to execute it "
                    "with EACCES."
                ),
                fix=(
                    f"Prefix the entry with '[perms=0755] {entry.image_path}=...' or place a "
                    f"'[perms=0555]' default directive above line {entry.line_no} in "
                    f"{entry.source_file}."
                ),
            )
        )
    return findings


def check_buildfiles(snapshot: Snapshot, config: RuleConfig) -> list[Finding]:
    """Run ELF library presence and ``bin/`` permission checks against buildfiles."""
    findings = _check_missing_libs(snapshot, config.binaries)
    findings.extend(_check_bin_perms(snapshot.build_entries))
    return findings
