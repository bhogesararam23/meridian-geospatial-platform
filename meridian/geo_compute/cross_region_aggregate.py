"""Cross-region result aggregation for partitioned compute.

Merges caller-supplied per-region result digests/hit lists without
loading global payloads into one process.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def aggregate_region_results(
        region_results: Sequence[Mapping],
        *,
        max_regions: int = 4096,
) -> dict:
    """Aggregate per-region result cards into a capped summary.

    Each card: ``{region_id, digest?, hit_count?, ok?, error?}``.
    """
    if max_regions < 1:
        raise ValueError("max_regions must be >= 1")
    rows: list = []
    errors: list = []
    truncated = False
    hit_total = 0
    ok_count = 0
    for raw in region_results:
        if len(rows) >= max_regions:
            truncated = True
            break
        if not isinstance(raw, Mapping):
            errors.append({"reason": "not_mapping"})
            continue
        rid = str(raw.get("region_id") or "").strip()
        if not rid:
            errors.append({"reason": "missing_region_id"})
            continue
        ok = raw.get("ok")
        if ok is True:
            ok_count += 1
        hits = raw.get("hit_count")
        try:
            hits_i = int(hits) if hits is not None else 0
        except (TypeError, ValueError):
            hits_i = 0
        hit_total += hits_i
        rows.append({
            "region_id": rid,
            "digest": raw.get("digest"),
            "hit_count": hits_i,
            "ok": ok,
            "error": raw.get("error"),
        })
    return {
        "ok": len(errors) == 0,
        "region_count": len(rows),
        "ok_count": ok_count,
        "hit_total": hit_total,
        "regions": rows,
        "errors": errors,
        "truncated": truncated,
        "executed": False,
        "note": (
            "Cross-region aggregate only — does not load global result "
            "payloads; peak memory tracks capped region_count."
        ),
    }


def merge_digest_sets(
        region_results: Sequence[Mapping],
        *,
        max_digests: int = 65_536,
) -> dict:
    """Union digests across regions with a hard cap."""
    if max_digests < 1:
        raise ValueError("max_digests must be >= 1")
    seen: set[str] = set()
    ordered: list[str] = []
    truncated = False
    for raw in region_results:
        if not isinstance(raw, Mapping):
            continue
        digs = raw.get("digests") or []
        if isinstance(digs, str):
            digs = [digs]
        single = raw.get("digest")
        if single:
            digs = list(digs) + [single]
        for d in digs:
            dig = str(d).removeprefix("sha256:").strip().lower()
            if not dig or dig in seen:
                continue
            if len(ordered) >= max_digests:
                truncated = True
                break
            seen.add(dig)
            ordered.append(dig)
        if truncated:
            break
    return {
        "ok": True,
        "digest_count": len(ordered),
        "digests": ordered,
        "truncated": truncated,
        "note": (
            "Digest union only — does not fetch blobs or invent digests."
        ),
    }
