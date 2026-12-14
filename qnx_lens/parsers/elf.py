"""ELF ``DT_NEEDED`` dependency extractor using ``pyelftools``."""

from __future__ import annotations

from pathlib import Path

from elftools.elf.dynamic import DynamicSection
from elftools.elf.elffile import ELFFile


def parse_elf_needed(binary_path: Path) -> list[str]:
    """Return all ``DT_NEEDED`` shared library names declared in an ELF binary."""
    needed: list[str] = []
    with binary_path.open("rb") as handle:
        elf = ELFFile(handle)
        for section in elf.iter_sections():
            if not isinstance(section, DynamicSection):
                continue
            for tag in section.iter_tags():
                if tag.entry.d_tag == "DT_NEEDED":
                    lib_name = str(getattr(tag, "needed", ""))
                    if lib_name and lib_name not in needed:
                        needed.append(lib_name)
    return needed
