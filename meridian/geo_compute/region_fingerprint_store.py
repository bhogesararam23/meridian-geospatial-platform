"""Region input fingerprint store for incremental recompute (offline).

Persists caller-supplied fingerprints without inventing dirty sets or
executing recompute.
"""
from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Mapping, Sequence

from .incremental import fingerprint_region_inputs


def plan_fingerprint_store_update(
        *,
        store_path: str | Path,
        region_inputs: Sequence[Mapping],
) -> dict:
    """Plan updating a fingerprint store from region input cards.

    Each card: ``{region_id, input_digests}`` where ``input_digests`` is
    a name→digest map. Does not write the file or invent digests.
    """
    rows = []
    skipped = []
    for raw in region_inputs:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        rid = str(raw.get("region_id") or "").strip()
        digests = raw.get("input_digests") or raw.get("inputs")
        if not rid or not isinstance(digests, Mapping):
            skipped.append({
                "region_id": rid or None,
                "reason": "missing_region_or_digests",
            })
            continue
        fp = fingerprint_region_inputs(rid, digests)
        rows.append({
            "region_id": rid,
            "input_count": fp.get("input_count"),
            "inputs": fp.get("inputs"),
        })
    payload = {
        "regions": rows,
        "region_count": len(rows),
        "dirty_invented": False,
        "digests_invented": False,
    }
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    return {
        "ok": True,
        "path": str(store_path),
        "regions": rows,
        "region_count": len(rows),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "byte_length": len(text.encode("utf-8")),
        "executed": False,
        "dirty_invented": False,
        "digests_invented": False,
        "note": (
            "Fingerprint store update plan only — write JSON after review; "
            "does not invent dirty regions or digests."
        ),
    }
