"""Ingest-pipeline stage activities (M3/GEO-0005).

Each activity is idempotent: re-execution after crash/lease-loss produces
the same canonical effects because underlying stores dedup on
deterministic keys. ctx provides conn, input, prior_outputs, heartbeat.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..workflow.errors import PermanentError, RetryableError


def _require(ctx, *keys):
    missing = [k for k in keys if k not in (ctx.input or {})]
    if missing:
        raise PermanentError(f"workflow input missing keys: {missing}")


# ---------------- stage: acquire ----------------

def acquire(ctx) -> dict:
    """Acquire the dataset snapshot into the immutable archive.

    Input: {dataset_id, archive_root?, url?, allow_http?, max_bytes?}
    Idempotent: archive is content-addressed; re-acquire of same bytes is a
    no-op put. Uses the M1 acquisition engine (policy-gated)."""
    _require(ctx, "dataset_id")
    from ..acquire.engine import acquire as do_acquire
    from ..archive.store import ArchiveStore
    inp = ctx.input
    store = ArchiveStore(inp.get("archive_root", "data/archive"))
    try:
        result = do_acquire(
            inp["dataset_id"], store,
            allow_http=bool(inp.get("allow_http", False)),
            allow_file=bool(inp.get("allow_file", False)),
            url_override=inp.get("url"),
            max_bytes=int(inp.get("max_bytes", 2 * 1024 ** 3)),
            timeout=float(inp.get("timeout", 60.0)))
    except Exception as exc:  # policy denial / network / safety → retryable?
        # PolicyDenied is deterministic → permanent; network → retryable.
        from ..acquire.policy import PolicyDenied
        from ..acquire.urlsafety import UrlSafetyError
        if isinstance(exc, (PolicyDenied, UrlSafetyError)):
            raise PermanentError(f"acquisition denied: {exc}") from exc
        raise RetryableError(f"acquisition failed: {exc}") from exc
    manifest = result.get("manifest", result)
    return {"dataset_id": inp["dataset_id"],
            "snapshot_sha256": manifest.get("sha256"),
            "size_bytes": manifest.get("size_bytes"),
            "archive_path": manifest.get("path") or manifest.get("locator"),
            "manifest": manifest}


# ---------------- stage: extract ----------------

def extract(ctx) -> dict:
    """Extract SourceRecords from the archived snapshot.

    Input: acquire output (snapshot_sha256, archive_path) + dataset_id,
    licence_domain, adapter (+ adapter kwargs)."""
    prior = ctx.prior_outputs or {}
    acq = prior.get("acquire") or {}
    _require(ctx, "dataset_id", "licence_domain", "adapter")
    if not acq.get("archive_path") and not acq.get("snapshot_sha256"):
        raise PermanentError("extract requires acquire output")
    from ..archive.store import ArchiveStore
    from ..extract.runner import run_extraction
    inp = ctx.input
    root = inp.get("archive_root", "data/archive")
    store = ArchiveStore(root)
    # locate archived bytes by sha256 or path
    sha = acq.get("snapshot_sha256")
    path = acq.get("archive_path")
    data = None
    if path and Path(path).is_file():
        data = Path(path).read_bytes()
    elif sha:
        # content-addressed lookup inside archive root
        for p in Path(root).rglob("*"):
            if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == sha:
                data = p.read_bytes()
                break
    if data is None:
        raise PermanentError(
            f"archived snapshot not found (sha256={sha}, path={path})")
    adapter = inp["adapter"]
    kwargs = dict(inp.get("adapter_kwargs") or {})
    try:
        res = run_extraction(
            ctx.conn, data, dataset_id=inp["dataset_id"], adapter=adapter,
            licence_domain=inp["licence_domain"],
            snapshot_sha256=sha,
            release_id=inp.get("release_id"), asset_id=inp.get("asset_id"),
            actor=f"pipeline/{ctx.workflow_id}", **kwargs)
    except Exception as exc:
        raise RetryableError(f"extraction failed: {exc}") from exc
    ctx.engine.conn.commit()
    return {"run_id": res["run_id"], "snapshot_sha256": res["snapshot_sha256"],
            "records_accepted": res["records_accepted"],
            "records_rejected": res["records_rejected"],
            "warnings": res["warnings"][:50]}


# ---------------- later stages (implemented in their workstreams) ----------------

def _pending(name):
    def f(ctx):
        raise PermanentError(f"stage {name!r} not yet implemented")
    return f


map_records = _pending("map")
match_entities = _pending("match")
assess_quality = _pending("quality")
submit_proposals = _pending("propose")
verify_proposals = _pending("verify")
decide_proposals = _pending("decide")
