"""Build the static browser bundle (``docs/app/hangwatch.zip`` + bundled samples)."""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "docs" / "app"
BUNDLED_SAMPLES = (
    "incident_bugs",
    "incident_fixed",
    "incident_inversion",
    "incident_inversion_fixed",
    "incident_orphan",
    "incident_orphan_fixed",
    "incident_hostage",
    "incident_hostage_fixed",
    "demo_live",
    "healthy",
)
ALLOWED_SUFFIXES = frozenset({".txt", ".json", ".build"})


def build_zip() -> Path:
    """Package ``hangwatch/*.py`` into ``docs/app/hangwatch.zip`` with deterministic ordering."""
    APP_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = APP_DIR / "hangwatch.zip"
    pkg_root = ROOT / "hangwatch"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for py_file in sorted(pkg_root.rglob("*.py")):
            arcname = py_file.relative_to(ROOT).as_posix()
            zf.write(py_file, arcname)
    return zip_path


def copy_samples() -> dict[str, list[str]]:
    """Copy text capture files for bundled samples into ``docs/app/samples/``."""
    samples_out = APP_DIR / "samples"
    if samples_out.exists():
        shutil.rmtree(samples_out)
    samples_out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, list[str]] = {}
    for name in BUNDLED_SAMPLES:
        src = ROOT / "samples" / name
        if not src.is_dir():
            continue
        dst = samples_out / name
        dst.mkdir(parents=True, exist_ok=True)
        files: list[str] = []
        for item in sorted(src.iterdir()):
            if item.is_file() and item.suffix in ALLOWED_SUFFIXES:
                shutil.copy2(item, dst / item.name)
                files.append(item.name)
        bin_src = src / "bin"
        if bin_src.is_dir():
            bin_dst = dst / "bin"
            bin_dst.mkdir(parents=True, exist_ok=True)
            for item in sorted(bin_src.iterdir()):
                if item.is_file():
                    shutil.copy2(item, bin_dst / item.name)
                    files.append(f"bin/{item.name}")
        manifest[name] = files
    (samples_out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    """Build ``docs/app/hangwatch.zip`` and bundled sample manifest."""
    zip_path = build_zip()
    manifest = copy_samples()
    print(f"Built {zip_path.relative_to(ROOT).as_posix()} ({len(manifest)} bundled samples)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
