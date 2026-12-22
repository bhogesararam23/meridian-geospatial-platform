"""Validate tile archive metadata records (no activation).

Checks structural fields for PMTiles / tileset catalogue rows before
any serving or activation step. Does not fetch objects and does not
mark tilesets ACTIVE.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence


REQUIRED_FIELDS = (
    "tileset_id",
    "min_zoom",
    "max_zoom",
    "pmtiles_sha256",
    "status",
)


def validate_tileset_record(row: Mapping[str, Any]) -> dict:
    """Validate one tileset catalogue / manifest record."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(row, Mapping):
        return {"ok": False, "errors": ["record must be an object"],
                "warnings": [], "activatable": False}

    for f in REQUIRED_FIELDS:
        if row.get(f) in (None, ""):
            errors.append(f"missing {f}")

    try:
        zmin = int(row["min_zoom"]) if "min_zoom" in row else None
        zmax = int(row["max_zoom"]) if "max_zoom" in row else None
    except (TypeError, ValueError):
        errors.append("min_zoom/max_zoom must be ints")
        zmin = zmax = None
    if zmin is not None and zmax is not None:
        if zmin < 0 or zmax > 22 or zmin > zmax:
            errors.append("invalid zoom range")

    digest = row.get("pmtiles_sha256")
    if digest not in (None, ""):
        s = str(digest).lower()
        if s.startswith("sha256:"):
            s = s[7:]
        if len(s) != 64 or any(c not in "0123456789abcdef" for c in s):
            errors.append("pmtiles_sha256 must be 64-char hex")

    status = str(row.get("status") or "")
    if status and status not in (
            "building", "ready", "active", "retired", "failed", "spool"):
        warnings.append(f"unrecognized status {status!r}")

    if status == "active":
        warnings.append(
            "record claims active — validation never activates tilesets"
        )

    tile_count = row.get("tile_count")
    if tile_count is not None:
        try:
            if int(tile_count) < 0:
                errors.append("tile_count must be >= 0")
        except (TypeError, ValueError):
            errors.append("tile_count must be an int")

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "activatable": False,  # always false — owner activation only
        "tileset_id": row.get("tileset_id"),
        "status": status or None,
        "note": (
            "Structural metadata check only — does not activate or serve "
            "tilesets; unapproved tilesets stay inactive."
        ),
    }


def validate_tileset_batch(rows: Sequence[Mapping[str, Any]]) -> dict:
    reports = [validate_tileset_record(r) for r in rows]
    ok_n = sum(1 for r in reports if r.get("ok"))
    return {
        "ok": ok_n == len(reports) and len(reports) > 0,
        "record_count": len(reports),
        "ok_count": ok_n,
        "fail_count": len(reports) - ok_n,
        "records": reports,
        "note": "Batch structural validation — never activates tilesets",
    }
