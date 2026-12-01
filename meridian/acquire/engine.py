"""Acquisition engine: registry card -> policy gate -> safe download -> archive -> profile -> manifest.

Offline-testable: `opener` and `resolver` are injectable; no network in tests.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from ..archive.store import ArchiveStore
from ..profiler.profiler import profile_file
from . import downloader
from .policy import PolicyDenied, require_eligible

DATASETS_DIR = Path(__file__).resolve().parents[2] / "source-manifests" / "datasets"


class AcquisitionError(Exception):
    pass


def load_card(datasets_dir: str | Path, dataset_id: str) -> dict:
    p = Path(datasets_dir) / f"{dataset_id}.json"
    if not p.exists():
        raise AcquisitionError(f"no dataset card: {dataset_id}")
    card = json.loads(p.read_text(encoding="utf-8"))
    if card.get("dataset_id") != dataset_id:
        raise AcquisitionError(f"card id mismatch: {card.get('dataset_id')} != {dataset_id}")
    return card


def pick_download_url(card: dict) -> str | None:
    """First http(s) download_urls entry; landing_page is NOT fetched (it's HTML)."""
    for u in (card.get("access") or {}).get("download_urls") or []:
        url = u.get("url") if isinstance(u, dict) else u
        if url and url.startswith(("https://", "http://")):
            return url
    return None


def acquire(dataset_id: str, archive: ArchiveStore, *,
            datasets_dir: str | Path = DATASETS_DIR,
            opener=None, resolver=None,
            allow_http: bool = False,
            max_bytes: int = downloader.DEFAULT_MAX_BYTES,
            timeout: float = downloader.DEFAULT_TIMEOUT) -> dict:
    """Run the full acquisition pipeline for one registry dataset."""
    card = load_card(datasets_dir, dataset_id)
    require_eligible(card)  # raises PolicyDenied — fail closed

    url = pick_download_url(card)
    if url is None:
        raise AcquisitionError(
            f"{dataset_id}: no http(s) download_urls entry "
            f"(access_mechanism={card['access'].get('access_mechanism')!r} may need manual/API path)")

    started = time.time()
    result = downloader.download(
        url, archive, allow_http=allow_http, max_bytes=max_bytes,
        timeout=timeout, opener=opener, resolver=resolver,
        meta={"dataset_id": dataset_id})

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
