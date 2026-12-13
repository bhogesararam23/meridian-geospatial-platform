"""Build protect-sets for ``ArchiveStore.gc_unreferenced``.

Extracts content digests from known locator shapes (object-store keys,
archive CAS sha256 fields) so GC never deletes active releases,
routing packages, or mrgbin artifacts referenced in metadata.
"""
from __future__ import annotations

import re
from typing import Iterable, Mapping

_SHA_RE = re.compile(r"\b([a-fA-F0-9]{64})\b")
_KEY_SHA_RE = re.compile(
    r"(?:^|/)(?:routing/(?:graph|mrgbin)|tiles?|archive)/([a-fA-F0-9]{64})(?:\.|$)"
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
    for key in ("sha256", "payload_sha256", "digest", "content_sha256"):
        v = rec.get(key)
        if isinstance(v, str) and len(v) == 64:
            out.add(v.lower())
    for key in ("key", "locator", "path", "uri"):
        out |= sha_from_text(rec.get(key) if isinstance(rec.get(key), str) else None)
    nested = rec.get("package") or rec.get("mrgbin") or rec.get("artifact")
    if isinstance(nested, dict):
        out |= sha_from_record(nested)
    return out


def protect_set_from_records(records: Iterable[Mapping | None]) -> set[str]:
    out: set[str] = set()
    for r in records:
        out |= sha_from_record(r)
    return out
