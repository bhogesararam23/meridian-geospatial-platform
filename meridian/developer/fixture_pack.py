"""Reproducible API fixture packs for external developer testing.

Bundles caller-supplied request/response fixtures without inventing
live API results or hosted sandbox endpoints.
"""
from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Mapping, Sequence


def inventory_fixture_pack(
        fixtures: Sequence[Mapping],
        *,
        api_version: str = "v1",
) -> dict:
    """Summarize fixture cards for a public API version."""
    rows = []
    skipped = []
    for raw in fixtures:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        fid = str(raw.get("fixture_id") or raw.get("id") or "").strip()
        path = str(raw.get("path") or raw.get("endpoint") or "").strip()
        if not fid or not path:
            skipped.append({"reason": "missing_id_or_path", "fixture_id": fid or None})
            continue
        rows.append({
            "fixture_id": fid,
            "path": path,
            "method": str(raw.get("method") or "GET").upper(),
            "status": raw.get("status"),
            "has_body": bool(raw.get("body") is not None or raw.get("response")),
            "licence_class": raw.get("licence_class"),
        })
    return {
        "ok": True,
        "api_version": str(api_version),
        "fixtures": rows,
        "fixture_count": len(rows),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "results_invented": False,
        "sandbox_hosted": False,
        "note": (
            "Fixture inventory only — does not invent live API results or "
            "host a public sandbox."
        ),
    }


def plan_fixture_pack_write(
        *,
        out_path: str | Path,
        inventory: Mapping,
) -> dict:
    """Plan writing a fixture pack JSON file (does not write)."""
    payload = {
        "api_version": inventory.get("api_version"),
        "fixtures": inventory.get("fixtures") or [],
        "results_invented": False,
        "sandbox_hosted": False,
    }
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    return {
        "ok": True,
        "path": str(out_path),
        "byte_length": len(text.encode("utf-8")),
        "fixture_count": len(payload["fixtures"]),
        "executed": False,
        "payload_preview_keys": sorted(payload.keys()),
        "note": (
            "Write plan only — caller writes JSON after review; does not "
            "invent responses."
        ),
    }
