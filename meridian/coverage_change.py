"""Geographic change-detection helpers (research — inventory only).

Compares two layer inventory snapshots by key without inventing
coordinates, feature geometries, or claiming a live subscription bus.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping


def _key(row: Mapping[str, Any]) -> str:
    layer = str(row.get("layer") or row.get("layer_id") or "unknown")
    scope = str(row.get("scope") or "default")
    return f"{layer}:{scope}"


def _metric(row: Mapping[str, Any]) -> dict:
    cells = row.get("cell_count")
    ents = row.get("entity_count")
    try:
        cells_n = int(cells) if cells is not None else None
    except (TypeError, ValueError):
        cells_n = None
    try:
        ents_n = int(ents) if ents is not None else None
    except (TypeError, ValueError):
        ents_n = None
    return {
        "cell_count": cells_n,
        "entity_count": ents_n,
        "updated_at": row.get("updated_at"),
        "source_dataset_id": row.get("source_dataset_id"),
    }


def diff_layer_snapshots(
        before: list[Mapping[str, Any]] | None,
        after: list[Mapping[str, Any]] | None,
) -> dict:
    """Diff two coverage inventory snapshots.

    Reports added/removed keys and metric deltas. Missing counts stay
    null — never fabricated. Does not emit spatial events.
    """
    bmap = {_key(r): _metric(r) for r in (before or []) if isinstance(r, Mapping)}
    amap = {_key(r): _metric(r) for r in (after or []) if isinstance(r, Mapping)}
    added = sorted(set(amap) - set(bmap))
    removed = sorted(set(bmap) - set(amap))
    changed = []
    for key in sorted(set(bmap) & set(amap)):
        b, a = bmap[key], amap[key]
        cell_delta = None
        ent_delta = None
        if b["cell_count"] is not None and a["cell_count"] is not None:
            cell_delta = a["cell_count"] - b["cell_count"]
        if b["entity_count"] is not None and a["entity_count"] is not None:
            ent_delta = a["entity_count"] - b["entity_count"]
        src_changed = b.get("source_dataset_id") != a.get("source_dataset_id")
        upd_changed = str(b.get("updated_at") or "") != str(a.get("updated_at") or "")
        if cell_delta or ent_delta or src_changed or upd_changed:
            changed.append({
                "key": key,
                "before": b,
                "after": a,
                "cell_delta": cell_delta,
                "entity_delta": ent_delta,
                "source_changed": src_changed,
                "updated_at_changed": upd_changed,
            })
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "unchanged_count": len(set(bmap) & set(amap)) - len(changed),
        "note": (
            "Inventory diff only — not a geometry change feed and not a "
            "spatial subscription bus."
        ),
    }
