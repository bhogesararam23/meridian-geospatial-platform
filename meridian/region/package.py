"""Regional offline packages — `.mrregion` (GEO-0011 M9-K, mandate §13).

A `.mrregion` file is a ZIP archive containing a `manifest.json` plus
the actual artifacts needed to use a region offline:

  vector/<tileset_key>.pmtiles   active vector tileset archives
  raster/<tileset_key>.tif       published source COGs (not rendered
                                 tiles — clients render offline)

The manifest records per-artifact sha256 + byte size, licence domains,
attribution, zoom range and CRS matrix, plus the region bounds and
build timestamp. `verify_package` re-hashes every member so a package
is self-checking after transport.

v1 scope: packaging + verification only. It does not subset tiles or
COGs to the region bounds — it ships whole active artifacts whose
coverage intersects the requested bounds. Spatial subsetting is a
later work package (same memory-bound caveat as §8.4 applies to
remote locators, which are read fully into memory).
"""
from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from ..storage import _local_path, read_ref

MANIFEST_NAME = "manifest.json"
MANIFEST_SCHEMA = "1.0"
PACKAGE_SUFFIX = ".mrregion"


def _norm_bounds(bounds) -> dict | None:
    """Accept {west,south,east,north} or (w,s,e,n) sequence."""
    if bounds is None:
        return None
    if isinstance(bounds, dict):
        return {k: float(bounds[k]) for k in
                ("west", "south", "east", "north")}
    w, s, e, n = (float(v) for v in bounds)
    return {"west": w, "south": s, "east": e, "north": n}


def _intersects(b: dict, bounds: dict | None) -> bool:
    if bounds is None or not b:
        return True
    return not (b["east"] < bounds["west"] or b["west"] > bounds["east"]
                or b["north"] < bounds["south"] or b["south"] > bounds["north"])


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _vector_entries(conn, bounds: dict | None) -> list[dict]:
    rows = conn.execute(
        "SELECT t.tileset_key, t.matrix_id, t.min_zoom, t.max_zoom,"
        " t.pmtiles_locator, t.pmtiles_sha256, t.tile_count, t.manifest,"
        " r.release_key, r.licence_domains"
        " FROM tile_tilesets t JOIN releases r ON r.release_id = t.release_id"
        " WHERE t.status = 'active'").fetchall()
    out = []
    for (key, matrix, z0, z1, loc, sha, count, manifest,
         rel_key, lic) in rows:
        b = (manifest or {}).get("bounds") or {}
        if not _intersects(b, bounds):
            continue
        out.append({
            "kind": "vector_tiles", "id": key,
            "arcname": f"vector/{key}.pmtiles",
            "locator": loc, "sha256": sha,
            "size_bytes": None,  # filled during write
            "matrix": matrix, "min_zoom": z0, "max_zoom": z1,
            "tile_count": count, "release_key": rel_key,
            "licence_domains": list(lic or []),
            "attribution": (manifest or {}).get("attribution"),
            "bounds": b or None})
    return out


def _raster_entries(conn, bounds: dict | None) -> list[dict]:
    rows = conn.execute(
        "SELECT ts.tileset_key, ts.min_zoom, ts.max_zoom, ts.manifest,"
        " a.asset_key, a.dataset_id, a.cog_locator, a.cog_sha256,"
        " a.cog_size_bytes, a.attribution, a.licence_domains,"
        " a.metadata->'bounds'"
        " FROM raster_tilesets ts"
        " JOIN raster_assets a ON a.asset_id = ts.asset_id"
        " WHERE ts.status = 'active' AND a.status = 'published'"
    ).fetchall()
    out = []
    for (key, z0, z1, tmanifest, akey, dsid, loc, sha, size,
         attr, lic, b) in rows:
        b = dict(b) if b else {}
        if not _intersects(b, bounds):
            continue
        out.append({
            "kind": "raster_cog", "id": key,
            "arcname": f"raster/{key}.tif",
            "locator": loc, "sha256": sha, "size_bytes": size,
            "asset_key": akey, "dataset_id": dsid,
            "min_zoom": z0, "max_zoom": z1,
            "licence_domains": list(lic or []),
            "attribution": attr, "bounds": b or None,
            "config": (tmanifest or {}).get("config")})
    return out


def _write_member(zf: zipfile.ZipFile, entry: dict) -> None:
    """Write the artifact bytes into the zip and fill size_bytes.
    Local locators stream from disk; remote locators go through
    read_ref (full bytes — same §8.4 caveat as archive assembly)."""
    loc = entry["locator"]
    if loc.startswith("s3://"):
        data = read_ref(loc)
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"{entry['id']}: sha256 mismatch on read")
        zf.writestr(entry["arcname"], data)
        entry["size_bytes"] = len(data)
        return
    path = _local_path(loc)
    if not path.is_file():
        raise FileNotFoundError(f"artifact missing: {loc}")
    actual = _sha256_file(path)
    if actual != entry["sha256"]:
        raise ValueError(
            f"{entry['id']}: sha256 mismatch "
            f"(expected {entry['sha256'][:12]}…, got {actual[:12]}…)")
    zf.write(path, entry["arcname"])
    entry["size_bytes"] = path.stat().st_size


def build_region(conn, *, region_id: str, name: str,
                 bounds=None, out_path: str | Path,
                 include=("vector", "raster"),
                 created_by: str = "meridian-cli") -> dict:
    """Build a .mrregion package. Returns the manifest dict."""
    b = _norm_bounds(bounds)
    entries = []
    if "vector" in include:
        entries += _vector_entries(conn, b)
    if "raster" in include:
        entries += _raster_entries(conn, b)
    if not entries:
        raise ValueError("no active artifacts match the region bounds")

    manifest = {
        "schema_version": MANIFEST_SCHEMA,
        "kind": "mrregion",
        "region_id": region_id,
        "name": name,
        "bounds": b,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "created_by": created_by,
        "generator": "meridian.region.package",
        "contents": [],
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for e in entries:
            _write_member(zf, e)
            manifest["contents"].append({
                k: v for k, v in e.items() if k != "locator"})
        zf.writestr(MANIFEST_NAME,
                    json.dumps(manifest, indent=2, sort_keys=True))
    return manifest


def load_manifest(path: str | Path) -> dict:
    with zipfile.ZipFile(path) as zf:
        return json.loads(zf.read(MANIFEST_NAME))


def verify_package(path: str | Path) -> dict:
    """Re-hash every packaged artifact against the manifest.
    Returns {ok, entries, errors}."""
    path = Path(path)
    errors = []
    try:
        manifest = load_manifest(path)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "entries": 0, "errors": [f"manifest: {exc}"]}
    n = 0
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        for c in manifest.get("contents", []):
            n += 1
            arc = c["arcname"]
            if arc not in names:
                errors.append(f"{c['id']}: missing {arc}")
                continue
            h = hashlib.sha256()
            with zf.open(arc) as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != c["sha256"]:
                errors.append(f"{c['id']}: sha256 mismatch")
            info = zf.getinfo(arc)
            if c.get("size_bytes") is not None \
                    and info.file_size != c["size_bytes"]:
                errors.append(f"{c['id']}: size mismatch")
    return {"ok": not errors, "entries": n, "errors": errors}
