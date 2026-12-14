"""Parser for QNX mkifs / mkqnximage ``.build`` files."""

from __future__ import annotations

import re

from hangwatch.model import BuildEntry

_ATTR_BLOCK_RE = re.compile(r"^\[([^\]]*)\]\s*(.*)$")
_KV_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=([^\s\]]+)")


def _parse_attrs(raw_attrs: str) -> dict[str, str]:
    """Extract ``key=value`` pairs from a ``[...]`` attribute block."""
    return {match.group(1): match.group(2) for match in _KV_RE.finditer(raw_attrs)}


def _split_mapping(rest: str) -> tuple[str, str]:
    """Split ``image_path=host_path`` (or bare path) into ``(image_path, host_path)``."""
    if "=" in rest:
        left, right = rest.split("=", 1)
        return left.strip(), right.strip()
    token = rest.strip()
    return token, token


def _extract_attrs(line: str) -> tuple[dict[str, str], str]:
    """Separate optional leading ``[attrs]`` from the entry body."""
    match = _ATTR_BLOCK_RE.match(line)
    if not match:
        return {}, line
    return _parse_attrs(match.group(1)), match.group(2).strip()


def _make_entry(
    attrs: dict[str, str],
    rest: str,
    default_perms: str | None,
    source_file: str,
    line_no: int,
) -> BuildEntry | None:
    """Create a :class:`BuildEntry` from a non-empty buildfile entry body."""
    image_path, host_path = _split_mapping(rest)
    if not image_path:
        return None
    return BuildEntry(
        image_path=image_path,
        host_path=host_path,
        entry_type=attrs.get("type", "file"),
        perms=attrs.get("perms", default_perms),
        source_file=source_file,
        line_no=line_no,
    )


def parse_buildfile(text: str, source_file: str = "<buildfile>") -> list[BuildEntry]:
    """Parse a QNX ``.build`` file into :class:`BuildEntry` items."""
    entries: list[BuildEntry] = []
    default_perms: str | None = None
    in_block = False

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if in_block:
            in_block = not (line == "}" or line.endswith("}"))
            continue
        if not line or line.startswith("#"):
            continue
        attrs, rest = _extract_attrs(line)
        if not rest:
            default_perms = attrs.get("perms", default_perms)
            continue
        if rest.endswith("{"):
            in_block = True
            rest = rest[:-1].rstrip()
        entry = _make_entry(attrs, rest, default_perms, source_file, line_no)
        if entry is not None:
            entries.append(entry)
    return entries
