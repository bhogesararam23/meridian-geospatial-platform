"""Build protect-sets for ``ArchiveStore.gc_unreferenced``.

Extracts content digests from known locator shapes (object-store keys,
archive CAS sha256 fields) so GC never deletes active releases,
routing packages, or mrgbin artifacts referenced in metadata.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

_SHA_RE = re.compile(r"\b([a-fA-F0-9]{64})\b")
_KEY_SHA_RE = re.compile(
    r"(?:^|/)(?:routing/(?:graph|mrgbin|overlay|partition_set|alt)|tiles?|archive)"
    r"/([a-fA-F0-9]{64})(?:\.|$)"
)


def sha_from_text(text: str | None) -> set[str]:
    if not text or not isinstance(text, str):
        return set()
    out: set[str] = set()
    for m in _KEY_SHA_RE.finditer(text):
        out.add(m.group(1).lower())
    if not out:
        for m in _SHA_RE.finditer(text):
            out.add(m.group(1).lower())
    return out


def sha_from_record(rec: Mapping | None) -> set[str]:
    """Pull digests from a package / mrgbin / tileset locator dict."""
    if not isinstance(rec, dict):
        return set()
    out: set[str] = set()
    for key in (
        "sha256", "payload_sha256", "digest", "content_sha256",
        "overlay_sha256", "partition_set_sha256", "graph_sha256",
    ):
        v = rec.get(key)
        if isinstance(v, str) and len(v) == 64:
            out.add(v.lower())
    parts = rec.get("partition_shas")
    if isinstance(parts, list):
        for p in parts:
            if isinstance(p, str) and len(p) == 64:
                out.add(p.lower())
    for key in ("key", "locator", "path", "uri"):
        out |= sha_from_text(rec.get(key) if isinstance(rec.get(key), str) else None)
    nested = (
        rec.get("package") or rec.get("mrgbin") or rec.get("artifact")
        or rec.get("mrgovl") or rec.get("overlay") or rec.get("mralt")
        or rec.get("alt")
    )
    if isinstance(nested, dict):
        out |= sha_from_record(nested)
    return out


def protect_set_from_records(records: Iterable[Mapping | None]) -> set[str]:
    out: set[str] = set()
    for r in records:
        out |= sha_from_record(r)
    return out


def records_from_generation_stats(stats: Mapping | None) -> list[dict]:
    """Flatten ``routing_graph_generations.stats`` into locator records.

    Recognises ``package``, ``mrgbin``, nested ``artifact``, and top-level
    sha/key fields. Safe on None / non-dict.
    """
    if not isinstance(stats, dict):
        return []
    out: list[dict] = []
    for key in ("package", "mrgbin", "mralt", "artifact", "tileset", "archive"):
        nested = stats.get(key)
        if isinstance(nested, dict):
            out.append({key: nested})
        elif isinstance(nested, list):
            for item in nested:
                if isinstance(item, dict):
                    out.append({key: item})
    # Direct locator-shaped stats (rare)
    if any(k in stats for k in ("sha256", "key", "locator")):
        out.append(dict(stats))
    return out


def protect_set_from_generation_stats(stats: Mapping | None) -> set[str]:
    return protect_set_from_records(records_from_generation_stats(stats))


def protect_set_from_catalogue(path) -> set[str]:
    """Load digests from a routing JSON artefact catalogue file."""
    from pathlib import Path
    import json
    p = Path(path)
    if not p.is_file():
        return set()
    doc = json.loads(p.read_text(encoding="utf-8"))
    arts = doc.get("artifacts") if isinstance(doc, dict) else None
    if not isinstance(arts, list):
        return set()
    out: set[str] = set()
    for a in arts:
        if isinstance(a, dict) and a.get("retired"):
            continue
        out |= sha_from_record(a if isinstance(a, dict) else None)
        if isinstance(a, dict) and isinstance(a.get("record"), dict):
            out |= sha_from_record(a["record"])
    return out


def protect_set_from_active_routing(conn) -> set[str]:
    """Collect digests referenced by ACTIVE routing generations.

    Uses ``stats.package`` / ``stats.mrgbin`` locators. Does not touch
    the pilot destructive paths; read-only SELECT.
    """
    rows = conn.execute(
        "SELECT stats FROM routing_graph_generations WHERE status='active'"
    ).fetchall()
    out: set[str] = set()
    for (stats,) in rows:
        if isinstance(stats, str):
            import json
            try:
                stats = json.loads(stats)
            except json.JSONDecodeError:
                continue
        out |= protect_set_from_generation_stats(stats)
    return out
