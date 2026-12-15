#!/usr/bin/env python3
"""Build a source-only zip of this repository.

Writes dist/meridian-source.zip and dist/meridian-source.zip.sha256.
The archive is not committed. It excludes VCS data, secrets, dependencies,
local databases, downloaded geographic archives, and generated binaries.
"""
from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "meridian-source.zip"

# Names that mean "skip this directory wherever it appears".
# "archive" and "data" are NOT in this set: those names also exist as
# source packages (meridian/archive). Only a top-level data or archive
# directory is bulk storage.
SKIP_ANYWHERE = {
    ".git", "node_modules", ".venv", "venv", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "pgdata",
}
SKIP_TOP_LEVEL = {"data", "archive"}
EXCLUDE_SUFFIXES = {
    ".pyc", ".pyo", ".zip", ".pmtiles", ".tif", ".tiff",
    ".gpkg", ".parquet", ".dump",
}
EXCLUDE_NAMES = {".env", ".env.deploy", ".env.local"}


def _skip(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    parts = rel.parts
    if parts and parts[0] in SKIP_TOP_LEVEL:
        return True
    if any(part in SKIP_ANYWHERE for part in parts):
        return True
    if path.name in EXCLUDE_NAMES or path.name.startswith(".env"):
        return True
    if path.suffix.lower() in EXCLUDE_SUFFIXES and path.name != "package_source.py":
        return True
    if "screenshot" in path.name.lower():
        return True
    return False


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and not _skip(p))
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "file_count": len(files),
        "excluded_directories": sorted(SKIP_ANYWHERE | SKIP_TOP_LEVEL),
        "excluded_suffixes": sorted(EXCLUDE_SUFFIXES),
        "note": "Source archive. Bulk data, secrets, and installed dependencies are omitted.",
    }
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("PACKAGING.json", json.dumps(manifest, indent=2) + "\n")
        for path in files:
            zf.write(path, path.relative_to(ROOT).as_posix())
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    (OUT.parent / (OUT.name + ".sha256")).write_text(
        f"{digest}  {OUT.name}\n", encoding="utf-8")
    with zipfile.ZipFile(OUT) as zf:
        names = zf.namelist()
    required = [
        "AGENTS.md", "README.md", "meridian/search/geocode.py",
        "meridian/archive/store.py",
        "meridian/migrations/0001_canonical_core.sql",
        "renderer/public/index.html", "renderer/src/main.js",
        "renderer/src/session.js",
    ]
    missing = [n for n in required if n not in names]
    if missing:
        raise SystemExit(f"archive missing {missing}")
    banned = [n for n in names if n.startswith(".git/") or n.endswith(".env")
              or "node_modules/" in n]
    if banned:
        raise SystemExit(f"archive contains excluded paths: {banned[:5]}")
    print(f"{OUT} bytes={OUT.stat().st_size} sha256={digest} files={len(names)}")


if __name__ == "__main__":
    main()
