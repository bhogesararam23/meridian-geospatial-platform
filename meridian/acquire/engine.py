"""Acquisition engine: registry card -> policy gate -> safe download -> archive -> profile -> manifest.

Offline-testable: `opener` and `resolver` are injectable; no network in tests.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path

from ..archive.store import ArchiveStore
from ..profiler.profiler import profile_file
from . import downloader
from .policy import require_eligible

DATASETS_DIR = Path(__file__).resolve().parents[2] / "source-manifests" / "datasets"
DATASET_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,127}$")
# per-URL access values that denote a directly fetchable artifact
DIRECT_ACCESS = {"direct", "unknown"}
# access_mechanism values whose download_urls may point at real artifacts
FETCHABLE_MECHANISMS = {"direct_download", "portal", "unknown"}


class AcquisitionError(Exception):
    pass


def load_card(datasets_dir: str | Path, dataset_id: str) -> dict:
    if not DATASET_ID_RE.match(dataset_id or ""):
        raise AcquisitionError(f"invalid dataset_id: {dataset_id!r}")
    p = Path(datasets_dir) / f"{dataset_id}.json"
    if not p.exists():
        raise AcquisitionError(f"no dataset card: {dataset_id}")
    card = json.loads(p.read_text(encoding="utf-8"))
    if card.get("dataset_id") != dataset_id:
        raise AcquisitionError(f"card id mismatch: {card.get('dataset_id')} != {dataset_id}")
    return card


def declared_download_urls(card: dict) -> set[str]:
    """URLs the card lists as download artifacts, including non-http schemes."""
    urls: set[str] = set()
    for entry in (card.get("access") or {}).get("download_urls") or []:
        url = entry.get("url") if isinstance(entry, dict) else entry
        if url:
            urls.add(str(url))
    return urls


def pick_download_url(card: dict, *, allow_file: bool = False) -> str | None:
    """First directly-fetchable artifact URL.

    - skips non-http(s) schemes (s3://, ftp://, ...) and file:// unless allow_file
    - skips entries whose per-URL access is not a direct-artifact value
      (e.g. access:"api" endpoints are not dataset files)
    - returns None when the card's access_mechanism is API/portal-only
    """
    access = card.get("access") or {}
    mechanism = access.get("access_mechanism")
    if mechanism not in FETCHABLE_MECHANISMS:
        return None
    for u in access.get("download_urls") or []:
        url = u.get("url") if isinstance(u, dict) else u
        uaccess = u.get("access") if isinstance(u, dict) else None
        if not url:
            continue
        if uaccess is not None and uaccess not in DIRECT_ACCESS:
            continue
        if url.startswith(("https://", "http://")):
            return url
        if allow_file and url.startswith("file://"):
            return url
    return None


def acquire(dataset_id: str, archive: ArchiveStore, *,
            datasets_dir: str | Path = DATASETS_DIR,
            opener=None, resolver=None,
            allow_http: bool = False, allow_file: bool = False,
            url_override: str | None = None,
            card: dict | None = None,
            max_bytes: int = downloader.DEFAULT_MAX_BYTES,
            timeout: float = downloader.DEFAULT_TIMEOUT) -> dict:
    """Run the full acquisition pipeline for one registry dataset."""
    if card is None:
        card = load_card(datasets_dir, dataset_id)
    require_eligible(card)  # raises PolicyDenied — fail closed

    url = url_override or pick_download_url(card, allow_file=allow_file)
    if url is None:
        raise AcquisitionError(
            f"{dataset_id}: no directly-fetchable download_urls entry "
            f"(access_mechanism={card['access'].get('access_mechanism')!r} may need manual/API path)")
    if url_override:
        declared = declared_download_urls(card)
        file_fixture = allow_file and str(url_override).startswith("file://")
        if url_override not in declared and not file_fixture:
            raise AcquisitionError(
                f"{dataset_id}: url override is not declared in the "
                "dataset card's download_urls")

    started = time.time()
    from . import go_worker

    used_go = False
    if go_worker.use_go_acquire() and opener is None:
        # Policy already passed. Go only moves bytes; Python keeps ledger/manifest.
        if url.startswith("file://") and allow_file:
            from .urlsafety import validate_url
            validate_url(url, allow_file=True)
            src = go_worker.file_url_to_path(url)
            go_res = go_worker.publish_local_file(
                dataset_id=dataset_id, source_path=src,
                archive_root=str(archive.root))
            archive.acknowledge_external_blob(
                go_res["sha256"], size_bytes=go_res.get("size_bytes"),
                source=url, meta={"dataset_id": dataset_id,
                                  "fetcher": go_res.get("fetcher"),
                                  "via": "go_worker"})
            result = {
                "sha256": go_res["sha256"],
                "size_bytes": go_res["size_bytes"],
                "deduplicated": False,
                "path": go_res["path"],
                "final_url": url,
                "redirects": 0,
                "content_type": "application/octet-stream",
            }
            used_go = True
        elif url.startswith("https://"):
            import os
            partial = None
            partial_dir = os.environ.get("MERIDIAN_ACQUIRE_PARTIAL_DIR", "").strip()
            if partial_dir:
                Path(partial_dir).mkdir(parents=True, exist_ok=True)
                partial = str(Path(partial_dir) / f"{dataset_id}.partial")
            go_res = go_worker.publish_https(
                dataset_id=dataset_id, url=url,
                archive_root=str(archive.root),
                max_bytes=max_bytes, timeout_s=timeout,
                partial_path=partial)
            archive.acknowledge_external_blob(
                go_res["sha256"], size_bytes=go_res.get("size_bytes"),
                source=url, meta={"dataset_id": dataset_id,
                                  "fetcher": go_res.get("fetcher"),
                                  "via": "go_worker"})
            result = {
                "sha256": go_res["sha256"],
                "size_bytes": go_res["size_bytes"],
                "deduplicated": False,
                "path": go_res["path"],
                "final_url": url,
                "redirects": 0,
                "content_type": "application/octet-stream",
            }
            used_go = True

    if not used_go:
        result = downloader.download(
            url, archive, allow_http=allow_http, allow_file=allow_file,
            max_bytes=max_bytes, timeout=timeout, opener=opener,
            resolver=resolver, meta={"dataset_id": dataset_id})

    profile = profile_file(result["path"])
    acquisition_id = f"{dataset_id}-{uuid.uuid4().hex[:12]}"
    manifest = {
        "schema_version": "1.0",
        "acquisition_id": acquisition_id,
        "dataset_id": dataset_id,
        "provider_id": card.get("provider_id"),
        "requested_url": url,
        "final_url": result["final_url"],
        "redirects": result["redirects"],
        "blob_sha256": result["sha256"],
        "size_bytes": result["size_bytes"],
        "deduplicated": result["deduplicated"],
        "content_type": result.get("content_type"),
        "profile": profile,
        "fetcher": "go_worker" if used_go else "python",
        "acquired_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_seconds": round(time.time() - started, 3),
        "licence_snapshot": {
            "name": (card.get("licence") or {}).get("name"),
            "spdx_id": (card.get("licence") or {}).get("spdx_id"),
            "licence_domain": card.get("licence_domain"),
            "admission_status": card.get("admission_status"),
        },
    }
    manifest_path = archive.write_manifest(acquisition_id, manifest)
    return {"manifest": manifest, "manifest_path": str(manifest_path),
            "profile": profile, "sha256": result["sha256"]}
