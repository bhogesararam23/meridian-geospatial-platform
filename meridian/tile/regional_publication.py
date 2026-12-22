"""Regional tile publication planning (CDN-compatible, no activation).

Plans per-region publication manifests with immutable cache headers and
CAS digests without activating tilesets or inventing remote copies.
"""
from __future__ import annotations

from collections.abc import Sequence

from meridian.archive.content_addressed_tile_store import tile_cas_key
from meridian.tile.http_range_plan import plan_cdn_headers


def plan_regional_publication(
        *,
        release_id: str,
        region_id: str,
        digests: Sequence[str],
        ext: str = "mvt",
        immutable: bool = True,
) -> dict:
    """Emit publication rows for digests scoped to one region."""
    if not str(release_id).strip():
        raise ValueError("release_id required")
    if not str(region_id).strip():
        raise ValueError("region_id required")
    rows = []
    errors = []
    for raw in digests:
        dig = str(raw).removeprefix("sha256:").strip().lower()
        if not dig:
            continue
        try:
            cas = tile_cas_key(dig, ext=ext)
            headers = plan_cdn_headers(
                etag=dig, size=0, immutable=immutable)
            rows.append({
                "digest": dig,
                "cas_key": cas.get("key"),
                "headers": headers.get("headers"),
            })
        except ValueError as e:
            errors.append({"digest": raw, "error": str(e)})
    return {
        "ok": len(errors) == 0,
        "release_id": str(release_id),
        "region_id": str(region_id),
        "artifact_count": len(rows),
        "artifacts": rows,
        "errors": errors,
        "cdn_compatible": True,
        "activatable": False,
        "executed": False,
        "note": (
            "Regional publication plan only — does not upload, invalidate "
            "CDN, or activate tilesets."
        ),
    }
