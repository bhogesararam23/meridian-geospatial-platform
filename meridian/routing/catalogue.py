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
    """Append or replace an artifact by sha256; write catalogue atomically.

    ``kind`` may be ``mrgbin``, ``mrgpkg``, ``mrgovl`` (border overlay),
    ``partition_set`` (ADR-0018 partition set + overlay digest), or
    ``mralt`` (MRALT01 landmark table sidecar).
    """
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
        "partition_set_sha256": record.get("partition_set_sha256"),
        "overlay_sha256": record.get("overlay_sha256"),
        "graph_sha256": record.get("graph_sha256"),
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


def register_mralt(
        path: str | Path,
        *,
        sha256: str,
        graph_sha256: str,
        key: str | None = None,
        size_bytes: int | None = None,
        landmarks: int | None = None,
        generation_id: str | None = None,
) -> dict:
    """Register an MRALT01 landmark sidecar linked to a graph digest.

    Does not invent landmark distances; caller supplies content hash.
    """
    if not isinstance(graph_sha256, str) or len(graph_sha256) != 64:
        raise ValueError("graph_sha256 required (64 hex)")
    record = {
        "sha256": sha256.lower(),
        "graph_sha256": graph_sha256.lower(),
        "key": key,
        "size_bytes": size_bytes,
        "landmarks": landmarks,
        "generation_id": generation_id,
        "format": "MRALT01",
    }
    return register(path, record, kind="mralt")


def register_partition_set(
        path: str | Path,
        *,
        partition_set_sha256: str,
        overlay_sha256: str,
        partition_shas: list[str] | None = None,
        key: str | None = None,
        size_bytes: int | None = None,
) -> dict:
    """Register an ADR-0018 partition set linking overlay + member digests.

    ``partition_set_sha256`` is the content id of the set (caller-computed).
    Does not invent member digests or directionality.
    """
    if not isinstance(overlay_sha256, str) or len(overlay_sha256) != 64:
        raise ValueError("overlay_sha256 required (64 hex)")
    members = [s.lower() for s in (partition_shas or []) if isinstance(s, str)]
    record = {
        "sha256": partition_set_sha256.lower(),
        "overlay_sha256": overlay_sha256.lower(),
        "partition_set_sha256": partition_set_sha256.lower(),
        "partition_shas": members,
        "key": key,
        "size_bytes": size_bytes,
        "format": "partition_set_v1",
    }
    return register(path, record, kind="partition_set")


def find_by_sha(path: str | Path, sha256: str) -> dict | None:
    doc = load_catalogue(path)
    sha = sha256.lower()
    for a in doc.get("artifacts") or []:
        if a.get("sha256") == sha:
            return a
    return None


def find_mralt_for_graph(path: str | Path, graph_sha256: str, *,
                         generation_id: str | None = None) -> dict | None:
    """Newest active MRALT01 entry linked to ``graph_sha256``.

    Optionally require ``generation_id``. Does not invent distances.
    """
    if not isinstance(graph_sha256, str) or len(graph_sha256) != 64:
        raise ValueError("graph_sha256 required (64 hex)")
    gsha = graph_sha256.lower()
    matches = []
    for a in list_active(path, kind="mralt"):
        rec = a.get("record") or {}
        linked = a.get("graph_sha256") or rec.get("graph_sha256")
        if linked != gsha:
            continue
        if generation_id is not None:
            gid = a.get("generation_id") or rec.get("generation_id")
            if gid != generation_id:
                continue
        matches.append(a)
    if not matches:
        return None
    matches.sort(key=lambda a: a.get("registered_at") or "", reverse=True)
    return matches[0]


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


def retire(path: str | Path, sha256: str, *, reason: str | None = None) -> dict:
    """Mark an artifact retired (soft). Does not delete CAS blobs."""
    p = Path(path)
    doc = load_catalogue(p)
    sha = sha256.lower()
    found = None
    for a in doc.get("artifacts") or []:
        if a.get("sha256") == sha:
            a["retired"] = True
            a["retired_at"] = datetime.now(timezone.utc).isoformat()
            if reason:
                a["retire_reason"] = reason
            found = a
            break
    if found is None:
        raise KeyError(f"artifact not in catalogue: {sha}")
    doc["updated_at"] = found["retired_at"]
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    tmp.replace(p)
    return found


def pin_generation(path: str | Path, generation_id: str, *,
                   kind: str | None = "mrgbin") -> dict | None:
    """Return the newest non-retired artifact for a generation_id."""
    matches = [
        a for a in list_active(path, kind=kind)
        if a.get("generation_id") == generation_id
        or (a.get("record") or {}).get("generation_id") == generation_id
    ]
    if not matches:
        return None
    matches.sort(key=lambda a: a.get("registered_at") or "", reverse=True)
    return matches[0]


def audit_catalogue(path: str | Path, *,
                    known_shas: set[str] | None = None) -> dict:
    """Report catalogue consistency without deleting anything.

    ``known_shas`` is an optional set of CAS object digests. Missing
    digests are reported as ``missing_blobs`` — never auto-deleted.
    """
    doc = load_catalogue(path)
    arts = list(doc.get("artifacts") or [])
    by_sha: dict[str, int] = {}
    retired = 0
    active = 0
    bad_sha = []
    for a in arts:
        sha = a.get("sha256")
        if not isinstance(sha, str) or len(sha) != 64:
            bad_sha.append(a)
            continue
        by_sha[sha] = by_sha.get(sha, 0) + 1
        if a.get("retired"):
            retired += 1
        else:
            active += 1
    duplicates = sorted(s for s, n in by_sha.items() if n > 1)
    missing = []
    if known_shas is not None:
        known = {s.lower() for s in known_shas}
        for sha in by_sha:
            if sha not in known:
                missing.append(sha)
    return {
        "ok": not bad_sha and not duplicates,
        "artifact_count": len(arts),
        "active": active,
        "retired": retired,
        "duplicate_shas": duplicates,
        "invalid_sha_entries": len(bad_sha),
        "missing_blobs": missing,
        "note": "audit only — GC must use ArchiveStore.gc with protect set",
    }


def verify_against_store(path: str | Path, store) -> dict:
    """Cross-check catalogue digests against an ArchiveStore-like object.

    ``store`` must expose ``has(sha256) -> bool``. Missing active blobs
    are reported; retired missing blobs are listed separately. Never
    deletes. Also audits linked ``graph_sha256`` / ``overlay_sha256`` /
    ``partition_set_sha256`` fields when present.
    """
    base = audit_catalogue(path)
    doc = load_catalogue(path)
    missing_active = []
    missing_retired = []
    missing_links = []
    checked = 0
    for a in doc.get("artifacts") or []:
        sha = a.get("sha256")
        if not isinstance(sha, str) or len(sha) != 64:
            continue
        checked += 1
        present = bool(store.has(sha))
        if not present:
            if a.get("retired"):
                missing_retired.append(sha)
            else:
                missing_active.append(sha)
        for link_key in (
            "graph_sha256", "overlay_sha256", "partition_set_sha256",
        ):
            link = a.get(link_key) or (a.get("record") or {}).get(link_key)
            if isinstance(link, str) and len(link) == 64:
                checked += 1
                if not store.has(link):
                    missing_links.append({
                        "artifact_sha256": sha,
                        "link": link_key,
                        "sha256": link.lower(),
                    })
    ok = (
        base.get("ok")
        and not missing_active
        and not missing_links
    )
    return {
        **base,
        "ok": ok,
        "checked": checked,
        "missing_active_blobs": missing_active,
        "missing_retired_blobs": missing_retired,
        "missing_link_blobs": missing_links,
        "note": (
            "Store verification only — does not GC; protect active digests "
            "before any ArchiveStore.gc_unreferenced execute."
        ),
    }


def catalogue_digest_set(path: str | Path) -> set[str]:
    """All sha256 digests referenced by a catalogue (incl. link fields)."""
    from meridian.archive.gc_protect import protect_set_from_catalogue
    return protect_set_from_catalogue(path)


def verify_catalogue_content(
        path: str | Path,
        store,
        *,
        sample_limit: int = 32,
        include_retired: bool = False,
) -> dict:
    """Presence check plus capped content re-hash of catalogue digests.

    Uses ``verify_against_store`` for has()-style presence, then
    ``store.verify_blobs`` on a deterministic sample of active digests
    (and links). Never deletes. Caps sample at 256 (store batch limit).
    """
    presence = verify_against_store(path, store)
    doc = load_catalogue(path)
    candidates: list[str] = []
    for a in doc.get("artifacts") or []:
        if a.get("retired") and not include_retired:
            continue
        sha = a.get("sha256")
        if isinstance(sha, str) and len(sha) == 64:
            candidates.append(sha.lower())
        for link_key in (
            "graph_sha256", "overlay_sha256", "partition_set_sha256",
        ):
            link = a.get(link_key) or (a.get("record") or {}).get(link_key)
            if isinstance(link, str) and len(link) == 64:
                candidates.append(link.lower())
    # Prefer digests that are present; skip known-missing for rehash sample
    missing = set(presence.get("missing_active_blobs") or [])
    missing |= {
        m.get("sha256") for m in (presence.get("missing_link_blobs") or [])
        if isinstance(m, dict) and isinstance(m.get("sha256"), str)
    }
    present = sorted({c for c in candidates if c not in missing})
    limit = max(0, min(int(sample_limit), 256))
    sample = present[:limit]
    content = None
    if sample and hasattr(store, "verify_blobs"):
        content = store.verify_blobs(sample)
    elif sample:
        # Minimal FakeStore / has-only: report skipped rehash
        content = {
            "ok": None,
            "verified_count": 0,
            "failed_count": 0,
            "verify_results": [],
            "skipped": True,
            "note": "store lacks verify_blobs — presence-only",
        }
    ok = bool(presence.get("ok")) and (
        content is None or content.get("ok") in (True, None)
    )
    return {
        **presence,
        "ok": ok,
        "content_sample_limit": limit,
        "content_sample_size": len(sample),
        "content_verify": content,
        "note": (
            "Catalogue presence + capped content re-hash — never deletes; "
            "combine with integrity-audit / GC protect before execute."
        ),
    }


def store_orphans_vs_catalogue(
        path: str | Path,
        store_shas: list[str] | set[str],
) -> dict:
    """Find store digests not referenced by the routing catalogue.

    Read-only planning for GC — does not delete. Active/retired catalogue
    digests are both treated as referenced. Combine with
    ``gc_protect_plan`` / active-routing protect before any execute.
    """
    referenced = catalogue_digest_set(path)
    orphans = []
    for sha in store_shas:
        if not isinstance(sha, str) or len(sha) != 64:
            continue
        s = sha.lower()
        if s not in referenced:
            orphans.append(s)
    orphans = sorted(set(orphans))
    return {
        "ok": True,
        "catalogue_digest_count": len(referenced),
        "store_digest_count": len([
            s for s in store_shas
            if isinstance(s, str) and len(s) == 64
        ]),
        "orphan_count": len(orphans),
        "orphans": orphans,
        "note": (
            "Catalogue-relative orphans only — ledger may still reference "
            "blobs; never delete without ArchiveStore.gc_unreferenced "
            "protect sets and grace period."
        ),
    }
