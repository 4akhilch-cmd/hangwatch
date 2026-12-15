"""Verify that every relative Markdown link in key documentation resolves to an existing path."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC_FILES = (
    "README.md",
    "docs/DEVPOST.md",
    "docs/VIDEO_SCRIPT.md",
    "docs/evidence/README.md",
    "CHANGELOG.md",
    "docs/codelab/debug-hung-qnx-procfs.md",
)
_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def check_file(doc_path: Path) -> list[str]:
    """Return a list of broken relative link error messages for ``doc_path``."""
    errors: list[str] = []
    text = doc_path.read_text(encoding="utf-8")
    for line_no, line in enumerate(text.splitlines(), start=1):
        for match in _LINK_RE.finditer(line):
            raw_target = match.group(1).strip().strip("<>")
            if not raw_target or raw_target.startswith(("#", "http://", "https://", "mailto:")):
                continue
            target_part = raw_target.split("#", 1)[0].split("?", 1)[0]
            if not target_part:
                continue
            resolved = (doc_path.parent / target_part).resolve()
            if not resolved.exists():
                rel = doc_path.relative_to(ROOT).as_posix()
                errors.append(f"{rel}:{line_no}: broken link -> {raw_target}")
    return errors


def main() -> int:
    """Check all configured documentation files for broken relative links."""
    broken: list[str] = []
    for rel_path in DOC_FILES:
        path = ROOT / rel_path
        if not path.is_file():
            broken.append(f"Missing doc file: {rel_path}")
            continue
        broken.extend(check_file(path))
    if broken:
        for err in broken:
            print(err)
        return 1
    print(f"OK: all relative links resolved in {len(DOC_FILES)} documentation files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
