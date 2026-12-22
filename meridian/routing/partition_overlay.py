"""Border-overlay artefact helpers for partitioned road graphs (ADR-0018).

Builds a JSON-serialisable overlay description from split adjacency data.
Does not write packages by default; hashing is content-addressed when
published through ArchiveStore. Never invents directionality.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any
from collections.abc import Mapping, Sequence

from meridian.routing.partition import (
    build_border_overlay,
    split_adjacency,
)


OVERLAY_FORMAT = "MRGOVL01"
OVERLAY_VERSION = 1


def overlay_document(
        adj: Sequence[Sequence[tuple[int, float]]],
        partitions: Sequence[int],
        *,
        mid_lon: float | None = None,
        mid_lat: float | None = None,
        source_graph_sha256: str | None = None,
) -> dict[str, Any]:
    """Build a deterministic border-overlay document.

    Stores directed overlay arcs as ``[u, v, w]`` lists sorted by (u, v, w).
    """
    internal, border_edges, border_nodes = split_adjacency(adj, partitions)
    overlay = build_border_overlay(
        internal, partitions, border_nodes, border_edges,
    )
    arcs: list[list[float | int]] = []
    for u, outs in enumerate(overlay):
        for v, w in outs:
            arcs.append([u, v, float(w)])
    arcs.sort(key=lambda a: (a[0], a[1], a[2]))
    border_sorted = sorted(border_nodes)
    doc = {
        "format": OVERLAY_FORMAT,
        "version": OVERLAY_VERSION,
        "node_count": len(partitions),
        "partition_count": (max(partitions) + 1) if partitions else 0,
        "mid_lon": mid_lon,
        "mid_lat": mid_lat,
        "border_nodes": border_sorted,
        "border_edge_count": len(border_edges),
        "overlay_arc_count": len(arcs),
        "overlay_arcs": arcs,
        "source_graph_sha256": source_graph_sha256,
        "note": (
            "Research overlay for ADR-0018; cross edges + intra-partition "
            "border SP. Not a routing package; do not invent directionality."
        ),
    }
    return doc


def overlay_canonical_bytes(doc: Mapping[str, Any]) -> bytes:
    """Canonical JSON bytes for content addressing."""
    return (json.dumps(dict(doc), sort_keys=True, separators=(",", ":"))
            + "\n").encode("utf-8")


def overlay_sha256(doc: Mapping[str, Any]) -> str:
    return hashlib.sha256(overlay_canonical_bytes(doc)).hexdigest()


def publish_overlay_bytes(
        store: Any,
        doc: Mapping[str, Any],
        *,
        key_prefix: str = "routing/overlay",
) -> dict[str, Any]:
    """Publish overlay JSON into an ArchiveStore-like object with ``put_bytes``.

    Returns ``{sha256, key, bytes}``. ``store.put_bytes`` must accept
    ``(data: bytes) -> dict`` with at least ``sha256``.
    """
    import io
    raw = overlay_canonical_bytes(doc)
    digest = hashlib.sha256(raw).hexdigest()
    if hasattr(store, "put_bytes"):
        put = store.put_bytes(raw)
    elif hasattr(store, "put_stream"):
        put = store.put_stream(io.BytesIO(raw))
    else:
        raise TypeError("store needs put_bytes or put_stream")
    sha = put.get("sha256", digest)
    key = f"{key_prefix.rstrip('/')}/{sha}.mrgovl.json"
    return {
        "ok": True,
        "sha256": sha,
        "key": key,
        "bytes": len(raw),
        "format": OVERLAY_FORMAT,
        "version": OVERLAY_VERSION,
        "put": put,
    }
