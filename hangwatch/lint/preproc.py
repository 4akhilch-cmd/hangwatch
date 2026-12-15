"""C comment stripping, conditional preprocessing, macro expansion, and function splitting."""

from __future__ import annotations

import re

from hangwatch.lint.model import CFunction, PreprocessedFile

_STRIP_RE = re.compile(
    r"//[^\n]*|/\*[\s\S]*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'",
)
_IFDEF_RE = re.compile(r"^\s*#\s*ifdef\s+([A-Za-z_]\w*)")
_IFNDEF_RE = re.compile(r"^\s*#\s*ifndef\s+([A-Za-z_]\w*)")
_IF_DEF_RE = re.compile(r"^\s*#\s*if\s+(!?)\s*defined\s*\(?\s*([A-Za-z_]\w*)\s*\)?")
_ELSE_RE = re.compile(r"^\s*#\s*else\b")
_ENDIF_RE = re.compile(r"^\s*#\s*endif\b")
_DEFINE_RE = re.compile(r"^\s*#\s*define\s+([A-Za-z_]\w*)(?:\s+(.*))?$")
_UNDEF_RE = re.compile(r"^\s*#\s*undef\s+([A-Za-z_]\w*)")
_FUNC_HDR_RE = re.compile(r"([A-Za-z_]\w*)\s*\(([^()]*)\)\s*$")
_CONTROL_KW = frozenset({"if", "for", "while", "switch", "else", "do", "return", "sizeof"})
_IDENT_RE = re.compile(r"\b([A-Za-z_]\w*)\b")


def strip_comments_and_strings(text: str) -> str:
    """Replace C comments and string/char literals with spaces while preserving newlines."""

    def _blank(match: re.Match[str]) -> str:
        tok = match.group(0)
        if tok.startswith(('"', "'")):
            return '""' if tok.startswith('"') else "''"
        return "\n" * tok.count("\n")

    return _STRIP_RE.sub(_blank, text)


def _expand_macros(line: str, macros: dict[str, str]) -> str:
    """Expand simple object-like macros in ``line`` up to two passes."""
    if not macros:
        return line
    out = line
    for _ in range(2):
        nxt = _IDENT_RE.sub(lambda m: macros.get(m.group(1), m.group(0)), out)
        if nxt == out:
            break
        out = nxt
    return out


def _eval_directive(line: str, defines: set[str], stack: list[bool]) -> bool:
    """Update conditional compilation ``stack`` for one directive line; return True if handled."""
    parent_active = all(stack)
    if m := _IFDEF_RE.match(line):
        stack.append(parent_active and (m.group(1) in defines))
        return True
    if m := _IFNDEF_RE.match(line):
        stack.append(parent_active and (m.group(1) not in defines))
        return True
    if m := _IF_DEF_RE.match(line):
        cond = (m.group(2) not in defines) if m.group(1) == "!" else (m.group(2) in defines)
        stack.append(parent_active and cond)
        return True
    if _ELSE_RE.match(line):
        if stack:
            outer = all(stack[:-1])
            stack[-1] = outer and (not stack[-1])
        return True
    if _ENDIF_RE.match(line):
        if stack:
            stack.pop()
        return True
    return False


def _extract_param_names(raw_params: str) -> list[str]:
    """Extract parameter identifier names from a C function parameter list."""
    cleaned = raw_params.strip()
    if not cleaned or cleaned == "void":
        return []
    names: list[str] = []
    for part in cleaned.split(","):
        tokens = _IDENT_RE.findall(part)
        if tokens:
            names.append(tokens[-1])
    return names


def _match_func_header(prefix: str) -> tuple[str, list[str]] | None:
    """Return ``(func_name, param_names)`` if ``prefix`` ends with a C function header."""
    flat = " ".join(prefix.split())
    if "=" in flat or flat.endswith(";"):
        return None
    match = _FUNC_HDR_RE.search(flat)
    if not match or match.group(1) in _CONTROL_KW:
        return None
    return match.group(1), _extract_param_names(match.group(2))


def split_functions(file_path: str, lines: list[str]) -> list[CFunction]:
    """Split preprocessed C lines into top-level :class:`CFunction` bodies by brace matching."""
    funcs: list[CFunction] = []
    depth = 0
    header_buf: list[str] = []
    cur: tuple[str, list[str], int] | None = None
    body: list[tuple[int, str]] = []

    for line_no, line in enumerate(lines, start=1):
        opens, closes = line.count("{"), line.count("}")
        if depth == 0:
            if opens > 0:
                before, after = line.split("{", 1)
                header_buf.append(before)
                parsed = _match_func_header(" ".join(header_buf))
                header_buf.clear()
                depth += opens - closes
                if parsed is not None:
                    cur = (parsed[0], parsed[1], line_no)
                    body = [(line_no, after)] if after.strip() else []
                    if depth == 0:
                        funcs.append(CFunction(file_path, cur[0], cur[1], cur[2], body))
                        cur = None
            elif ";" in line or line.lstrip().startswith("#"):
                header_buf.clear()
            elif line.strip():
                header_buf.append(line)
        else:
            body.append((line_no, line))
            depth = max(0, depth + opens - closes)
            if depth == 0 and cur is not None:
                funcs.append(CFunction(file_path, cur[0], cur[1], cur[2], body))
                cur = None
    return funcs


def preprocess_c(file_path: str, text: str, defines: set[str] | None = None) -> PreprocessedFile:
    """Strip comments/strings, evaluate ``#ifdef`` blocks, expand macros, and split functions."""
    active_defs = set(defines or set())
    stripped = strip_comments_and_strings(text)
    macros: dict[str, str] = {}
    stack: list[bool] = []
    out_lines: list[str] = []

    for raw_line in stripped.splitlines():
        if _eval_directive(raw_line, active_defs, stack):
            out_lines.append("")
            continue
        if not all(stack):
            out_lines.append("")
            continue
        if m := _DEFINE_RE.match(raw_line):
            name, val = m.group(1), (m.group(2) or "").strip()
            active_defs.add(name)
            if val:
                macros[name] = _expand_macros(val, macros)
            out_lines.append("")
            continue
        if m := _UNDEF_RE.match(raw_line):
            active_defs.discard(m.group(1))
            macros.pop(m.group(1), None)
            out_lines.append("")
            continue
        if raw_line.lstrip().startswith("#"):
            out_lines.append("")
            continue
        out_lines.append(_expand_macros(raw_line, macros))

    funcs = split_functions(file_path, out_lines)
    return PreprocessedFile(file=file_path, lines=out_lines, macros=macros, functions=funcs)
