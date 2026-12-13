"""Publish MRGBIN01 binaries as content-addressed object-store artifacts.

Companion to ``package.publish`` (gzipped JSON packages). Binary graphs
remain MRGBIN01-compatible; this module only handles hashing, store put,
and a locator record suitable for ``stats.mrgbin``.

Does not invent MRGBIN02. Directionality completeness should be recorded
alongside from ``directionality.summarize_edges`` / package meta.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

STORE_KIND = "routing/mrgbin"
STORE_EXT = "mrgbin"


def publish_file(path: str | os.PathLike, store=None, *,
                 actor: str = "meridian/routing",
                 generation_id: str | None = None,
                 directionality: dict | None = None,
                 extra: dict | None = None) -> dict:
    """Put an existing ``.mrgbin`` into the object store.

    Returns a locator record (key, sha256, size). Does not write Postgres
    unless the caller merges the record into ``stats``.
    """
    from ..storage import open_store, sha256_file

    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"mrgbin not found: {p}")
    # Sanity: MRGBIN01 magic
    with open(p, "rb") as fh:
        magic = fh.read(8)
    if magic != b"MRGBIN01":
        raise ValueError(f"not MRGBIN01 (magic={magic!r}): {p}")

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
        "format": STORE_EXT,
        "mrgbin_version": "MRGBIN01",
        "key": key,
        "sha256": ref.sha256,
        "size_bytes": ref.size_bytes,
        "generation_id": generation_id,
        "directionality": directionality,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "published_by": actor,
        "backend": ref.backend,
    }
    if extra:
        record.update(extra)
    return record


def attach_to_generation(conn, generation_id: str, record: dict) -> dict:
    """Merge ``stats.mrgbin`` locator for a routing generation."""
    gid = str(generation_id)
    conn.execute(
        "UPDATE routing_graph_generations SET stats ="
        " COALESCE(stats, '{}'::jsonb) || %s::jsonb"
        " WHERE generation_id=%s",
        (json.dumps({"mrgbin": record}), gid))
    return record


def register_catalogue(record: dict, catalogue_path: str | os.PathLike) -> dict:
    """Register a published mrgbin locator into a JSON artefact catalogue."""
    from . import catalogue
    return catalogue.register(catalogue_path, record, kind="mrgbin")


def verify_record(record: dict, store=None) -> dict:
    """Re-fetch by key and confirm sha256 / MRGBIN01 magic."""
    from ..storage import open_store, sha256_hex

    if not isinstance(record, dict) or not record.get("key"):
        raise ValueError("record must include content-addressed key")
    store = store or open_store()
    data = store.get_key(record["key"])
    digest = sha256_hex(data)
    expected = record.get("sha256")
    ok = (expected is None or digest == expected) and data[:8] == b"MRGBIN01"
    return {
        "ok": ok,
        "key": record["key"],
        "sha256": digest,
        "expected_sha256": expected,
        "size_bytes": len(data),
        "magic": data[:8].decode("ascii", errors="replace"),
    }
