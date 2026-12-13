"""Publish MRALT01 landmark sidecars as content-addressed artifacts.

Companion to ``mrgbin_publish``. Does not invent MRGBIN02 or alter
MRGBIN01. Callers must supply the linked graph digest.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

STORE_KIND = "routing/alt"
STORE_EXT = "mralt"
MAGIC = b"MRALT01\0"


def publish_file(path: str | os.PathLike, *,
                 graph_sha256: str,
                 store=None,
                 actor: str = "meridian/routing",
                 generation_id: str | None = None,
                 landmarks: int | None = None,
                 extra: dict | None = None) -> dict:
    """Put an existing ``.mralt`` into the object store."""
    from ..storage import open_store, sha256_file

    if not isinstance(graph_sha256, str) or len(graph_sha256) != 64:
        raise ValueError("graph_sha256 required (64 hex)")
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"mralt not found: {p}")
    with open(p, "rb") as fh:
        magic = fh.read(8)
    if magic != MAGIC:
        raise ValueError(f"not MRALT01 (magic={magic!r}): {p}")

    store = store or open_store()
    ref = store.put_file(
        STORE_KIND, p, ext=STORE_EXT,
        content_type="application/octet-stream")
    file_sha, size = sha256_file(p)
    if ref.sha256 != file_sha or ref.size_bytes != size:
        raise ValueError(
            "store publish digest mismatch "
            f"(file={file_sha}/{size} store={ref.sha256}/{ref.size_bytes})")
    key = f"{STORE_KIND}/{ref.sha256}.{STORE_EXT}"
    record = {
        "format": "MRALT01",
        "key": key,
        "sha256": ref.sha256,
        "size_bytes": ref.size_bytes,
        "graph_sha256": graph_sha256.lower(),
        "landmarks": landmarks,
        "generation_id": generation_id,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "published_by": actor,
        "backend": ref.backend,
    }
    if extra:
        record.update(extra)
    return record


def attach_to_generation(conn, generation_id: str, record: dict) -> dict:
    """Merge ``stats.mralt`` locator for a routing generation."""
    gid = str(generation_id)
    conn.execute(
        "UPDATE routing_graph_generations SET stats ="
        " COALESCE(stats, '{}'::jsonb) || %s::jsonb"
        " WHERE generation_id=%s",
        (json.dumps({"mralt": record}), gid))
    return record


def register_catalogue(record: dict, catalogue_path: str | os.PathLike) -> dict:
    from . import catalogue
    return catalogue.register_mralt(
        catalogue_path,
        sha256=record["sha256"],
        graph_sha256=record["graph_sha256"],
        key=record.get("key"),
        size_bytes=record.get("size_bytes"),
        landmarks=record.get("landmarks"),
        generation_id=record.get("generation_id"),
    )


def verify_record(record: dict, store=None) -> dict:
    from ..storage import open_store, sha256_hex

    if not isinstance(record, dict) or not record.get("key"):
        raise ValueError("record must include content-addressed key")
    store = store or open_store()
    data = store.get_key(record["key"])
    digest = sha256_hex(data)
    expected = record.get("sha256")
    ok = (expected is None or digest == expected) and data[:8] == MAGIC
    return {
        "ok": ok,
        "key": record["key"],
        "sha256": digest,
        "expected": expected,
        "format_ok": data[:8] == MAGIC,
        "graph_sha256": record.get("graph_sha256"),
    }
