"""Idempotency key inventory for acquire jobs (file-backed planning).

Tracks completed keys without a message bus. Does not authorize datasets
or invent completed work.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from collections.abc import Mapping, Sequence


def load_completed_keys(path: str | Path) -> dict:
    """Load a JSON list/object of completed idempotency keys."""
    p = Path(path)
    if not p.is_file():
        return {"ok": False, "reason": "missing", "keys": [], "path": str(p)}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return {"ok": False, "reason": str(e), "keys": [], "path": str(p)}
    keys: list[str] = []
    if isinstance(data, list):
        keys = [str(k) for k in data if str(k).strip()]
    elif isinstance(data, Mapping):
        raw = data.get("keys") or data.get("completed") or []
        if isinstance(raw, list):
            keys = [str(k) for k in raw if str(k).strip()]
        else:
            keys = [str(k) for k in data.keys() if str(k).strip()]
    else:
        return {"ok": False, "reason": "unsupported_shape", "keys": [], "path": str(p)}
    # Dedupe preserve order
    seen: set[str] = set()
    ordered = []
    for k in keys:
        if k in seen:
            continue
        seen.add(k)
        ordered.append(k)
    return {
        "ok": True,
        "path": str(p),
        "keys": ordered,
        "key_count": len(ordered),
        "note": "Loaded completed keys only — does not invent completions.",
    }


def plan_idempotency_filter(
        tickets: Sequence[Mapping],
        completed_keys: Sequence[str],
) -> dict:
    """Split tickets into accept vs skip-by-idempotency."""
    done = {str(k) for k in completed_keys if str(k).strip()}
    accept, skip = [], []
    for raw in tickets:
        if not isinstance(raw, Mapping):
            skip.append({"reason": "not_mapping"})
            continue
        key = str(raw.get("idempotency_key") or raw.get("job_id") or "")
        row = {
            "job_id": raw.get("job_id"),
            "idempotency_key": key or None,
            "kind": raw.get("kind"),
        }
        if key and key in done:
            skip.append({**row, "reason": "idempotency_hit"})
        else:
            accept.append(row)
    return {
        "ok": True,
        "accept": accept,
        "accept_count": len(accept),
        "skip": skip,
        "skip_count": len(skip),
        "completed_key_count": len(done),
        "executed": False,
        "note": (
            "Idempotency filter plan only — does not mutate tickets or "
            "write the completed-key store."
        ),
    }


def plan_append_completed(
        store_path: str | Path,
        new_keys: Sequence[str],
        *,
        existing: Sequence[str] | None = None,
) -> dict:
    """Plan appending newly completed keys to a store file."""
    base = list(existing or [])
    seen = {str(k) for k in base}
    added = []
    for k in new_keys:
        ks = str(k).strip()
        if not ks or ks in seen:
            continue
        seen.add(ks)
        added.append(ks)
    merged = base + added
    return {
        "ok": True,
        "path": str(store_path),
        "existing_count": len(base),
        "added": added,
        "added_count": len(added),
        "merged_count": len(merged),
        "merged_keys": merged,
        "executed": False,
        "updated_at": time.time(),
        "note": (
            "Append plan only — write JSON explicitly after review."
        ),
    }
