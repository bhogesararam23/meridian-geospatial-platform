"""Artifact publication planning for acquire job outputs (CAS).

Plans content-addressed publication of worker artifacts without writing
blobs or bypassing authorization.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from meridian.archive.content_addressed_tile_store import tile_cas_key


def plan_artifact_publication(
        *,
        job_id: str,
        digests: Sequence[str],
        kind: str = "blob",
        ext: str = "bin",
) -> dict:
    """Plan CAS keys for digests produced by an acquire job."""
    if not str(job_id).strip():
        raise ValueError("job_id required")
    keys = []
    errors = []
    for d in digests:
        dig = str(d).removeprefix("sha256:").strip().lower()
        if not dig:
            continue
        try:
            if kind == "tile":
                row = tile_cas_key(dig, ext=ext)
                keys.append({
                    "digest": dig,
                    "key": row["key"],
                    "kind": "tile",
                })
            else:
                if len(dig) < 4 or any(c not in "0123456789abcdef" for c in dig):
                    raise ValueError("digest must be hex sha256")
                key = f"acquire/sha256/{dig[:2]}/{dig}.{str(ext).lstrip('.')}"
                keys.append({"digest": dig, "key": key, "kind": "blob"})
        except ValueError as e:
            errors.append({"digest": d, "error": str(e)})
    return {
        "ok": len(errors) == 0,
        "job_id": str(job_id),
        "artifact_count": len(keys),
        "artifacts": keys,
        "errors": errors,
        "executed": False,
        "note": (
            "Artifact publication plan only — does not write CAS objects or "
            "authorize datasets."
        ),
    }
