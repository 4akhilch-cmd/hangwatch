"""ELF ``DT_NEEDED`` and symbol resolution helpers using ``pyelftools`` (with stdlib fallback)."""

from __future__ import annotations

import importlib
import struct
from pathlib import Path
from typing import Any

_ELF_MAGIC = b"\x7fELF"
_ELFCLASS64 = 2
_ELFDATA2LSB = 1
_SHT_SYMTAB = 2
_SHT_DYNSYM = 11
_STT_OBJECT = 1
_ELF64_EHDR_MIN = 64
_ELF64_SHDR_SIZE = 64
_ELF64_SYM_SIZE = 24


def parse_elf_needed(binary_path: Path) -> list[str]:
    """Return all ``DT_NEEDED`` shared library names declared in an ELF binary."""
    dynamic_mod: Any = importlib.import_module("elftools.elf.dynamic")
    elffile_mod: Any = importlib.import_module("elftools.elf.elffile")
    needed: list[str] = []
    with binary_path.open("rb") as handle:
        elf = elffile_mod.ELFFile(handle)
        for section in elf.iter_sections():
            if not isinstance(section, dynamic_mod.DynamicSection):
                continue
            for tag in section.iter_tags():
                if tag.entry.d_tag == "DT_NEEDED":
                    lib_name = str(getattr(tag, "needed", ""))
                    if lib_name and lib_name not in needed:
                        needed.append(lib_name)
    return needed


def _read_cstr(blob: bytes, offset: int) -> str:
    """Decode a NUL-terminated UTF-8 string from ``blob`` starting at ``offset``."""
    if offset < 0 or offset >= len(blob):
        return ""
    end = blob.find(b"\x00", offset)
    raw = blob[offset:] if end == -1 else blob[offset:end]
    return raw.decode("utf-8", errors="replace")


def _scan_elf64_symtab(
    data: bytes, sym_off: int, sym_size: int, str_blob: bytes, addr: int
) -> str | None:
    """Scan one little-endian ELF64 symbol table for an object symbol containing ``addr``."""
    pos = sym_off
    end = min(len(data), sym_off + sym_size)
    while pos + _ELF64_SYM_SIZE <= end:
        st_name, st_info, _, _, st_value, st_size = struct.unpack_from("<IBBHQQ", data, pos)
        pos += _ELF64_SYM_SIZE
        if (st_info & 0x0F) != _STT_OBJECT:
            continue
        if st_value <= addr < st_value + max(st_size, 1):
            name = _read_cstr(str_blob, st_name)
            if name:
                return name
    return None


def _symbol_at_stdlib(binary_path: Path, addr: int) -> str | None:
    """Pure-Python ELF64 little-endian fallback used when ``pyelftools`` is unavailable."""
    data = binary_path.read_bytes()
    if len(data) < _ELF64_EHDR_MIN or data[:4] != _ELF_MAGIC:
        return None
    if data[4] != _ELFCLASS64 or data[5] != _ELFDATA2LSB:
        return None
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum = struct.unpack_from("<HH", data, 58)
    if e_shentsize < _ELF64_SHDR_SIZE or e_shoff + e_shentsize * e_shnum > len(data):
        return None
    sections = [
        struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize) for i in range(e_shnum)
    ]
    for target_type in (_SHT_SYMTAB, _SHT_DYNSYM):
        for sh in sections:
            sh_type, sh_off, sh_size, sh_link = sh[1], sh[4], sh[5], sh[6]
            if sh_type != target_type or sh_link >= len(sections):
                continue
            str_sh = sections[sh_link]
            str_blob = data[str_sh[4] : str_sh[4] + str_sh[5]]
            found = _scan_elf64_symtab(data, sh_off, sh_size, str_blob, addr)
            if found is not None:
                return found
    return None


def symbol_at(binary_path: Path, addr: int) -> str | None:
    """Return the ELF object symbol name at ``addr`` from ``.symtab`` or ``.dynsym``."""
    if not binary_path.is_file():
        return None
    try:
        elffile_mod: Any = importlib.import_module("elftools.elf.elffile")
        sections_mod: Any = importlib.import_module("elftools.elf.sections")
    except ModuleNotFoundError:
        return _symbol_at_stdlib(binary_path, addr)
    try:
        with binary_path.open("rb") as handle:
            elf = elffile_mod.ELFFile(handle)
            for sec_name in (".symtab", ".dynsym"):
                sec = elf.get_section_by_name(sec_name)
                if not isinstance(sec, sections_mod.SymbolTableSection):
                    continue
                for sym in sec.iter_symbols():
                    if sym.entry.st_info.type != "STT_OBJECT":
                        continue
                    start = int(sym.entry.st_value)
                    size = max(int(sym.entry.st_size), 1)
                    if start <= addr < start + size and sym.name:
                        return str(sym.name)
    except OSError:
        return None
    return None
