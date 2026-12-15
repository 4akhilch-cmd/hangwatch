"""Cross-platform 30-second judge verification script for Hangwatch."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRITICAL_EXIT = 2


def _tool_bin(name: str) -> str:
    """Resolve a console script living next to the active Python executable."""
    scripts_dir = Path(sys.executable).parent
    suffix = ".exe" if os.name == "nt" else ""
    candidate = scripts_dir / f"{name}{suffix}"
    return str(candidate) if candidate.is_file() else name


def _run(cmd: list[str], expected_codes: set[int] | None = None) -> None:
    """Run a subprocess command and raise if its exit code is unexpected."""
    allowed = expected_codes or {0}
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    print(f"+ {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=ROOT, env=env, check=False)
    if proc.returncode not in allowed:
        msg = f"Command failed with exit code {proc.returncode}: {' '.join(cmd)}"
        raise SystemExit(msg)


def _venv_python() -> Path:
    """Path of the interpreter inside the repository's ``.venv``."""
    sub = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return ROOT / ".venv" / sub


def _bootstrap() -> None:
    """On a fresh clone: create ``.venv``, install ``.[dev]`` and re-run inside it."""
    venv_py = _venv_python()
    if Path(sys.prefix).resolve() == (ROOT / ".venv").resolve():
        return
    if not venv_py.is_file():
        _run([sys.executable, "-m", "venv", str(ROOT / ".venv")])
    _run([str(venv_py), "-m", "pip", "install", "-q", "-e", ".[dev]"])
    raise SystemExit(subprocess.run([str(venv_py), __file__], cwd=ROOT, check=False).returncode)


def main() -> int:
    """Execute quality gates, sample analyses, and before/after fix verification."""
    _bootstrap()
    (ROOT / "reports").mkdir(parents=True, exist_ok=True)
    _run([sys.executable, "scripts/build_web.py"])
    _run([sys.executable, "scripts/check_links.py"])
    _run([sys.executable, "scripts/claims_check.py"])
    _run([_tool_bin("ruff"), "check", "."])
    _run([_tool_bin("ruff"), "format", "--check", "."])
    _run([_tool_bin("mypy"), "--strict", "hangwatch"])
    _run([_tool_bin("pytest"), "--cov=hangwatch", "--cov-fail-under=90"])

    hangwatch_bin = _tool_bin("hangwatch")
    _run(
        [
            hangwatch_bin,
            "analyze",
            "samples/incident_bugs",
            "--binary",
            "samples/incident_bugs/bin/hangwatchd",
            "--binary",
            "samples/incident_bugs/bin/mutex_demo",
            "--html",
            "reports/demo.html",
            "--offline",
        ],
        expected_codes={CRITICAL_EXIT},
    )
    _run([hangwatch_bin, "analyze", "samples/incident_fixed", "--offline"], expected_codes={0})
    _run(
        [
            hangwatch_bin,
            "verify",
            "samples/incident_bugs",
            "samples/incident_fixed",
            "--html",
            "reports/verify.html",
        ],
        expected_codes={0},
    )
    _run(
        [
            hangwatch_bin,
            "verify",
            "samples/incident_inversion",
            "samples/incident_inversion_fixed",
            "--html",
            "reports/verify_inversion.html",
        ],
        expected_codes={0},
    )
    _run(
        [
            hangwatch_bin,
            "verify",
            "samples/incident_orphan",
            "samples/incident_orphan_fixed",
            "--html",
            "reports/verify_orphan.html",
        ],
        expected_codes={0},
    )
    hostage_pidin = ROOT / "samples" / "incident_hostage" / "pidin_1.txt"
    if hostage_pidin.is_file() and "STOPPED" in hostage_pidin.read_text(
        encoding="utf-8", errors="replace"
    ):
        _run(
            [
                hangwatch_bin,
                "verify",
                "samples/incident_hostage",
                "samples/incident_hostage_fixed",
                "--html",
                "reports/verify_hostage.html",
            ],
            expected_codes={0},
        )
    _run([hangwatch_bin, "lint", "target/src"], expected_codes={CRITICAL_EXIT})
    _run(
        [hangwatch_bin, "lint", "target/src", "--define", "HANGWATCH_FIXED"],
        expected_codes={0},
    )
    print("=" * 56)
    print("HANGWATCH JUDGE CHECK: PASS")
    print("Reports: reports/demo.html, reports/verify.html")
    print("=" * 56)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
