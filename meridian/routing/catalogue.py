"""Routing artifact catalogue helpers (content-addressed registration).

Registers package/mrgbin locator records into a JSON catalogue file for
ops discovery without requiring Postgres. Does not invent formats.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping


def load_catalogue(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_file():
        return {"ok": True, "version": 1, "artifacts": []}
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError("catalogue must be a JSON object")
    doc.setdefault("version", 1)
    doc.setdefault("artifacts", [])
    return doc


def register(path: str | Path, record: Mapping, *,
             kind: str = "mrgbin") -> dict:
    """Append or replace an artifact by sha256; write catalogue atomically."""
    p = Path(path)
    doc = load_catalogue(p)
    arts = list(doc.get("artifacts") or [])
    sha = record.get("sha256")
    if not isinstance(sha, str) or len(sha) != 64:
        raise ValueError("record.sha256 required (64 hex)")
    entry = {
        "kind": kind,
        "sha256": sha.lower(),
        "key": record.get("key"),
        "size_bytes": record.get("size_bytes"),
        "generation_id": record.get("generation_id"),
        "format": record.get("format") or record.get("mrgbin_version") or kind,
        "registered_at": datetime.now(timezone.utc).isoformat(),
        "record": dict(record),
    }
    arts = [a for a in arts if a.get("sha256") != entry["sha256"]]
    arts.append(entry)
    doc["artifacts"] = arts
    doc["updated_at"] = entry["registered_at"]
    doc["ok"] = True
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    tmp.replace(p)
    return entry


def find_by_sha(path: str | Path, sha256: str) -> dict | None:
    doc = load_catalogue(path)
    sha = sha256.lower()
    for a in doc.get("artifacts") or []:
        if a.get("sha256") == sha:
            return a
    return None


def list_active(path: str | Path, *, kind: str | None = None) -> list[dict]:
    doc = load_catalogue(path)
    out = []
    for a in doc.get("artifacts") or []:
        if a.get("retired"):
            continue
        if kind and a.get("kind") != kind:
            continue
        out.append(a)
    return out
