"""Geographic search query planning (offline, no DB).

Chooses which regional index generations to hit based on explicit
country filters and/or a query bbox — without loading a global index
into memory or inventing generation membership.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def _norm_countries(countries: Sequence[str] | None) -> list[str]:
    if not countries:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in countries:
        cc = str(raw or "").strip().upper()
        if len(cc) != 2 or not cc.isalpha() or cc in seen:
            continue
        seen.add(cc)
        out.append(cc)
    return out


def plan_search_regions(
        *,
        available_regions: Sequence[Mapping],
        countries: Sequence[str] | None = None,
        bbox: Sequence[float] | None = None,
        max_regions: int = 32,
) -> dict:
    """Select regional generations for a federated search.

    Each ``available_regions`` entry needs ``generation_id`` and may
    include ``scope``, ``countries`` (list), and optional ``bbox``
    ``[west,south,east,north]``. Callers supply membership — this
    planner never invents which countries a generation covers.
    """
    if max_regions <= 0:
        raise ValueError("max_regions must be positive")
    want_cc = set(_norm_countries(countries))
    want_bbox = None
    if bbox is not None:
        if len(bbox) != 4:
            raise ValueError("bbox must be west,south,east,north")
        want_bbox = tuple(float(x) for x in bbox)
        west, south, east, north = want_bbox
        if west > east or south > north:
            raise ValueError("bbox west<=east and south<=north required")

    selected: list[dict] = []
    skipped: list[dict] = []
    for raw in available_regions:
        gid = str(raw.get("generation_id") or "").strip()
        if not gid:
            skipped.append({"reason": "missing_generation_id", "region": dict(raw)})
            continue
        scope = str(raw.get("scope") or "regional")
        region_cc = set(_norm_countries(raw.get("countries")))
        region_bbox = raw.get("bbox")
        reasons_skip: list[str] = []

        if want_cc and region_cc and region_cc.isdisjoint(want_cc):
            reasons_skip.append("country_mismatch")
        if want_cc and not region_cc and scope != "global":
            # Regional without declared countries cannot satisfy a country filter.
            reasons_skip.append("undeclared_countries")
        if want_bbox and region_bbox is not None:
            if len(region_bbox) != 4:
                reasons_skip.append("invalid_region_bbox")
            else:
                rw, rs, re, rn = (float(x) for x in region_bbox)
                # No overlap ⇒ skip
                if re < want_bbox[0] or rw > want_bbox[2] or rn < want_bbox[1] or rs > want_bbox[3]:
                    reasons_skip.append("bbox_disjoint")

        if reasons_skip:
            skipped.append({
                "generation_id": gid,
                "reasons": reasons_skip,
            })
            continue
        selected.append({
            "generation_id": gid,
            "scope": scope,
            "countries": sorted(region_cc),
        })
        if len(selected) >= max_regions:
            break

    # Count matching candidates to detect truncation honestly.
    candidate_ok = 0
    for raw in available_regions:
        gid = str(raw.get("generation_id") or "").strip()
        if not gid:
            continue
        scope = str(raw.get("scope") or "regional")
        region_cc = set(_norm_countries(raw.get("countries")))
        if want_cc and region_cc and region_cc.isdisjoint(want_cc):
            continue
        if want_cc and not region_cc and scope != "global":
            continue
        if want_bbox and raw.get("bbox") is not None and len(raw["bbox"]) == 4:
            rw, rs, re, rn = (float(x) for x in raw["bbox"])
            if (re < want_bbox[0] or rw > want_bbox[2]
                    or rn < want_bbox[1] or rs > want_bbox[3]):
                continue
        candidate_ok += 1
    truncated = candidate_ok > max_regions

    return {
        "ok": True,
        "selected": selected,
        "selected_count": len(selected),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "countries_filter": sorted(want_cc),
        "bbox_filter": list(want_bbox) if want_bbox else None,
        "max_regions": int(max_regions),
        "truncated": truncated,
        "note": (
            "Geographic query plan only — does not execute search or invent "
            "region membership; federation still uses SearchService."
        ),
    }
