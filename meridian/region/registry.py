"""Region registry + independently activatable regional releases
(GEO-0011 M9-K).

A region is a named scope (bounds, countries). A region release is one
versioned `.mrregion` package, spatially subset to the region, deep-verified
at build time, stored content-addressed in the object store and registered
with the identity of the sources it was cut from. Activation re-verifies
the stored bytes, retires only THIS region's previous release and
activates the new one atomically; rollback is activating an older one.
Staleness is derived at read time by comparing the recorded sources with
what is active now.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path

from psycopg.types.json import Jsonb

from ..storage import open_store, read_ref, _local_path
from . import package as pkg
from .subset import norm_bounds

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


class RegionError(Exception):
    pass


def define_region(conn, region_id: str, name: str, bounds,
                  countries: list[str] | None = None,
                  description: str | None = None) -> dict:
    if not _ID.match(region_id or ""):
        raise RegionError("region_id must match [a-z0-9][a-z0-9-]{0,62}")
    b = norm_bounds(bounds)
    ccs = sorted({c.strip().upper() for c in (countries or []) if c})
    if not all(len(c) == 2 and c.isalpha() for c in ccs):
        raise RegionError("countries must be ISO alpha-2 codes")
    row = conn.execute(
        "SELECT bounds, countries FROM regions WHERE region_id=%s",
        (region_id,)).fetchone()
    if row:
        if row[0] != b or list(row[1]) != ccs:
            raise RegionError(
                f"region {region_id!r} already exists with different "
                "bounds/countries; regions are immutable once released — "
                "define a new region id")
        return {"region_id": region_id, "created": False}
    conn.execute(
        "INSERT INTO regions (region_id, name, bounds, countries,"
        " description) VALUES (%s,%s,%s,%s,%s)",
        (region_id, name, Jsonb(b), ccs, description))
    conn.commit()
    return {"region_id": region_id, "created": True, "bounds": b,
            "countries": ccs}


def _region(conn, region_id: str) -> tuple:
    row = conn.execute(
        "SELECT region_id, name, bounds, countries FROM regions"
        " WHERE region_id=%s", (region_id,)).fetchone()
    if not row:
        raise RegionError(f"region {region_id!r} not defined")
    return row


def _source_versions(conn, manifest: dict, countries: list[str]) -> dict:
    out = {"vector": [], "raster": [], "search_generations": []}
    for c in manifest.get("contents", []):
        item = {"id": c["id"], "source_sha256": c.get("source_sha256")
                or c.get("sha256")}
        if c["kind"] == "vector_tiles":
            item["release_key"] = c.get("release_key")
            out["vector"].append(item)
        else:
            item["asset_key"] = c.get("asset_key")
            out["raster"].append(item)
    if countries:
        for gid, scope, ccs in conn.execute(
                "SELECT generation_id::text, scope, scope_countries FROM"
                " search_index_generations WHERE status='active'"
                " AND (scope_countries IS NULL OR scope_countries && %s)",
                (countries,)).fetchall():
            out["search_generations"].append(
                {"generation_id": gid, "scope": scope})
    return out


def build_release(conn, region_id: str, *, store=None,
                  include=("vector", "raster"),
                  created_by: str = "meridian-cli") -> dict:
    """Build, deep-verify and register the next version (status 'built')."""
    _, name, bounds, countries = _region(conn, region_id)
    store = store or open_store()
    with tempfile.TemporaryDirectory(prefix="region-build-") as td:
        out = Path(td) / f"{region_id}.mrregion"
        manifest = pkg.build_region(
            conn, region_id=region_id, name=name, bounds=bounds,
            out_path=out, include=include, created_by=created_by,
            subset=True)
        ver = pkg.verify_package(out, deep=True)
        if not ver["ok"]:
            raise RegionError(f"built package failed verification: "
                              f"{ver['errors'][:3]}")
        ref = store.put_file("regionpkgs", out, ext="mrregion",
                             content_type="application/zip")
    version = conn.execute(
        "SELECT COALESCE(max(version),0)+1 FROM region_releases"
        " WHERE region_id=%s", (region_id,)).fetchone()[0]
    sv = _source_versions(conn, manifest, list(countries))
    rid = conn.execute(
        "INSERT INTO region_releases (region_id, version, status,"
        " package_locator, package_sha256, package_size_bytes, manifest,"
        " source_versions) VALUES (%s,%s,'built',%s,%s,%s,%s,%s)"
        " RETURNING release_id",
        (region_id, version, str(ref), ref.sha256, ref.size_bytes,
         Jsonb(manifest), Jsonb(sv))).fetchone()[0]
    conn.commit()
    return {"release_id": str(rid), "region_id": region_id,
            "version": version, "status": "built",
            "package_sha256": ref.sha256, "size_bytes": ref.size_bytes,
            "locator": str(ref), "entries": ver["entries"],
            "source_versions": sv}


def _stored_sha(locator: str) -> str:
    if locator.startswith("s3://"):
        return hashlib.sha256(read_ref(locator)).hexdigest()
    p = _local_path(locator)
    if not p.is_file():
        raise RegionError(f"package missing: {locator}")
    return pkg._sha256_file(p)


def activate_release(conn, release_id: str, reason: str = "") -> dict:
    """Re-verify the stored package, retire THIS region's current active
    release, activate this one. Idempotent for an already-active release.
    Other regions are untouched."""
    row = conn.execute(
        "SELECT region_id, status, package_locator, package_sha256,"
        " version FROM region_releases WHERE release_id=%s",
        (release_id,)).fetchone()
    if not row:
        raise RegionError("region release not found")
    region_id, status, loc, sha, version = row
    if status == "active":
        return {"release_id": release_id, "region_id": region_id,
                "status": "active", "idempotent_replay": True}
    if status == "failed":
        raise RegionError("cannot activate a failed release")
    actual = _stored_sha(loc)
    if actual != sha:
        raise RegionError(
            f"stored package checksum mismatch ({actual[:12]}… != "
            f"{sha[:12]}…) — refusing to activate")
    with conn.transaction():
        conn.execute("SELECT region_id FROM regions WHERE region_id=%s"
                     " FOR UPDATE", (region_id,))
        conn.execute(
            "UPDATE region_releases SET status='retired',"
            " retired_at=clock_timestamp() WHERE region_id=%s AND"
            " status='active'", (region_id,))
        conn.execute(
            "UPDATE region_releases SET status='active',"
            " activated_at=clock_timestamp(), retired_at=NULL"
            " WHERE release_id=%s", (release_id,))
    conn.commit()
    return {"release_id": release_id, "region_id": region_id,
            "version": version, "status": "active", "reason": reason}


def active_release(conn, region_id: str) -> dict | None:
    r = conn.execute(
        "SELECT release_id, version, package_locator, package_sha256,"
        " package_size_bytes, manifest, source_versions, built_at,"
        " activated_at FROM region_releases WHERE region_id=%s AND"
        " status='active'", (region_id,)).fetchone()
    if not r:
        return None
    return {"release_id": str(r[0]), "version": r[1], "locator": r[2],
            "package_sha256": r[3], "size_bytes": r[4], "manifest": r[5],
            "source_versions": r[6], "built_at": r[7].isoformat(),
            "activated_at": r[8].isoformat() if r[8] else None}


def staleness(conn, rel: dict) -> list[str]:
    """Reasons the active release no longer matches current sources."""
    reasons = []
    # Staleness follows CONTENT identity: a source is current while its
    # sha256 is still served by some active artifact, even if it was
    # re-registered under a different tileset key (a rebuild that produced
    # identical bytes must not invalidate regional packages).
    now_vec = {r[0]: r[1] for r in conn.execute(
        "SELECT t.tileset_key, t.pmtiles_sha256 FROM tile_tilesets t"
        " WHERE t.status='active'").fetchall()}
    for v in rel["source_versions"].get("vector", []):
        cur = now_vec.get(v["id"])
        if cur == v["source_sha256"] or \
                v["source_sha256"] in now_vec.values():
            continue
        if cur is None:
            reasons.append(f"vector tileset {v['id']} is no longer active")
        else:
            reasons.append(f"vector tileset {v['id']} was rebuilt")
    now_ras = {r[0]: r[1] for r in conn.execute(
        "SELECT ts.tileset_key, a.cog_sha256 FROM raster_tilesets ts JOIN"
        " raster_assets a ON a.asset_id=ts.asset_id WHERE"
        " ts.status='active' AND a.status='published'").fetchall()}
    for v in rel["source_versions"].get("raster", []):
        cur = now_ras.get(v["id"])
        if cur == v["source_sha256"] or \
                v["source_sha256"] in now_ras.values():
            continue
        if cur is None:
            reasons.append(f"raster tileset {v['id']} is no longer active")
        else:
            reasons.append(f"raster asset {v['id']} was replaced")
    active_gens = {r[0] for r in conn.execute(
        "SELECT generation_id::text FROM search_index_generations"
        " WHERE status='active'").fetchall()}
    for g in rel["source_versions"].get("search_generations", []):
        if g["generation_id"] not in active_gens:
            reasons.append(f"search generation {g['scope']} is no longer "
                           "active")
    return reasons


def list_regions(conn) -> list[dict]:
    out = []
    for rid, name, bounds, countries, desc in conn.execute(
            "SELECT region_id, name, bounds, countries, description"
            " FROM regions ORDER BY region_id").fetchall():
        rel = active_release(conn, rid)
        item = {"region_id": rid, "name": name, "bounds": bounds,
                "countries": list(countries), "description": desc,
                "active_release": None, "state": "unreleased"}
        if rel:
            reasons = staleness(conn, rel)
            item["active_release"] = {
                k: rel[k] for k in ("release_id", "version",
                                    "package_sha256", "size_bytes",
                                    "built_at", "activated_at")}
            item["active_release"]["contents"] = [
                {k: c.get(k) for k in ("id", "kind", "tile_count",
                                       "pixels", "size_bytes", "sha256")}
                for c in rel["manifest"].get("contents", [])]
            item["stale_reasons"] = reasons
            item["state"] = "stale" if reasons else "current"
        out.append(item)
    return out


def list_releases(conn, region_id: str) -> list[dict]:
    return [{"release_id": str(r[0]), "version": r[1], "status": r[2],
             "package_sha256": r[3], "size_bytes": r[4],
             "built_at": r[5].isoformat()}
            for r in conn.execute(
                "SELECT release_id, version, status, package_sha256,"
                " package_size_bytes, built_at FROM region_releases"
                " WHERE region_id=%s ORDER BY version DESC",
                (region_id,)).fetchall()]
