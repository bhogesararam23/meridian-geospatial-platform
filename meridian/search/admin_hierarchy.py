"""Administrative hierarchy helpers for search ranking (offline).

Builds parent/child walk plans from caller-supplied admin edges. Does
not invent jurisdictions or load PostGIS boundaries.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def index_edges(edges: Sequence[Mapping]) -> dict:
    """Index parent→children and child→parent from explicit edges.

    Each edge needs ``parent_id`` and ``child_id``. Optional ``level``
    (parent level name) is preserved for display only.
    """
    children: dict[str, list[str]] = {}
    parent_of: dict[str, str] = {}
    levels: dict[str, str] = {}
    for e in edges:
        p = str(e.get("parent_id") or "").strip()
        c = str(e.get("child_id") or "").strip()
        if not p or not c or p == c:
            continue
        children.setdefault(p, [])
        if c not in children[p]:
            children[p].append(c)
        # First parent wins — conflicting parents are reported separately.
        if c not in parent_of:
            parent_of[c] = p
        lvl = e.get("level")
        if lvl:
            levels[p] = str(lvl)
    conflicts = []
    for e in edges:
        c = str(e.get("child_id") or "").strip()
        p = str(e.get("parent_id") or "").strip()
        if c and p and parent_of.get(c) and parent_of[c] != p:
            conflicts.append({"child_id": c, "parents": sorted({
                parent_of[c], p})})
    # Dedupe conflicts
    seen = set()
    uniq = []
    for row in conflicts:
        key = (row["child_id"], tuple(row["parents"]))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(row)
    return {
        "ok": True,
        "parent_of": parent_of,
        "children": {k: list(v) for k, v in children.items()},
        "levels": levels,
        "edge_count": sum(len(v) for v in children.values()),
        "conflict_count": len(uniq),
        "conflicts": uniq,
        "note": (
            "Caller-supplied admin edges only — does not invent hierarchy "
            "or resolve conflicts automatically."
        ),
    }


def walk_ancestors(
        entity_id: str,
        parent_of: Mapping[str, str],
        *,
        max_depth: int = 16,
) -> dict:
    """Walk parent links from an entity; stops on cycle or missing link."""
    eid = str(entity_id).strip()
    if not eid:
        raise ValueError("entity_id required")
    if max_depth <= 0:
        raise ValueError("max_depth must be positive")
    chain = [eid]
    seen = {eid}
    cur = eid
    truncated = False
    for _ in range(max_depth):
        nxt = parent_of.get(cur)
        if not nxt:
            break
        if nxt in seen:
            return {
                "ok": False,
                "entity_id": eid,
                "chain": chain,
                "cycle": True,
                "truncated": False,
                "note": "Cycle detected in caller-supplied parent links",
            }
        chain.append(nxt)
        seen.add(nxt)
        cur = nxt
    else:
        truncated = parent_of.get(cur) is not None
    return {
        "ok": True,
        "entity_id": eid,
        "chain": chain,
        "depth": len(chain) - 1,
        "cycle": False,
        "truncated": truncated,
        "note": "Ancestor walk over caller-supplied links only",
    }


def boost_by_admin_containment(
        *,
        candidate_ids: Sequence[str],
        focus_id: str,
        parent_of: Mapping[str, str],
        boost: float = 0.05,
) -> dict:
    """Soft score boost when a candidate is an ancestor/descendant of focus.

    Returns per-id boosts in [0, boost] — caller applies to ranking.
    """
    if boost < 0:
        raise ValueError("boost must be non-negative")
    focus_walk = walk_ancestors(focus_id, parent_of)
    focus_set = set(focus_walk.get("chain") or [])
    out = {}
    for cid in candidate_ids:
        cid_s = str(cid).strip()
        if not cid_s:
            continue
        if cid_s in focus_set:
            out[cid_s] = float(boost)
            continue
        cand_walk = walk_ancestors(cid_s, parent_of)
        cand_set = set(cand_walk.get("chain") or [])
        if focus_id in cand_set:
            out[cid_s] = float(boost)
        else:
            out[cid_s] = 0.0
    return {
        "ok": True,
        "focus_id": str(focus_id),
        "boosts": out,
        "boost_value": float(boost),
        "note": (
            "Soft containment boosts only — does not rewrite search scores "
            "or invent admin links."
        ),
    }
