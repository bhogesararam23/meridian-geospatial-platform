"""refresh_snapshot workflow (GEO-0011 M9-J): the automated half of a
source-change rebuild trigger.

acquire (policy-gated, immutable archive) -> stage (resumable bulk
staging) -> reconcile (independent invariants). It deliberately stops at
STAGING: promotion into canonical data, release building and search/tile
activation remain explicit, policy-gated steps listed by
``freshness.rebuild_plan`` — a changed upstream must never silently
change what is being served.

Input: {dataset_id, url (must be declared in the dataset card), kind:
'features'|'alt_names', archive_root?, features_snapshot? (required for
alt_names reconcile), batch_size?}
"""
from __future__ import annotations

from ..workflow.errors import PermanentError, RetryableError


def refresh_stage(ctx) -> dict:
    from ..acquire.engine import load_card
    from ..archive.store import ArchiveStore
    from . import geonames_bulk as gb
    inp = ctx.input or {}
    acq = (ctx.prior_outputs or {}).get("acquire") or {}
    sha = acq.get("snapshot_sha256")
    if not sha:
        raise PermanentError("refresh_stage requires acquire output")
    kind = inp.get("kind")
    if kind not in ("features", "alt_names"):
        raise PermanentError("kind must be 'features' or 'alt_names'")
    card = load_card(inp.get("datasets_dir", "source-manifests/datasets"),
                     inp["dataset_id"])
    domain = card.get("licence_domain")
    store = ArchiveStore(inp.get("archive_root", "data/archive"))
    path = store.blob_path(sha)
    kw = dict(dataset_id=inp["dataset_id"], snapshot_sha256=sha,
              licence_domain=domain,
              batch_size=int(inp.get("batch_size", gb.DEFAULT_BATCH)))
    try:
        if kind == "features":
            res = gb.stage_features(ctx.conn, path, **kw)
        else:
            res = gb.stage_alt_names(ctx.conn, path, **kw)
    except gb.IngestBusy as exc:
        raise RetryableError(str(exc)) from exc
    except ValueError as exc:
        raise PermanentError(str(exc)) from exc
    return {"kind": kind, "snapshot_sha256": sha,
            "status": res["status"], "lines_done": res["lines_done"],
            "rows_inserted": res["rows_inserted"],
            "rows_rejected": res["rows_rejected"],
            "resumed_from": res.get("resumed_from", 0),
            "job_key": res["job_key"]}


def refresh_reconcile(ctx) -> dict:
    from . import geonames_bulk as gb
    inp = ctx.input or {}
    st = (ctx.prior_outputs or {}).get("stage") or {}
    sha = st.get("snapshot_sha256")
    if st.get("status") != "completed":
        raise RetryableError("staging not complete")
    if inp.get("kind") == "features":
        rec = gb.reconcile(ctx.conn, dataset_id=inp["dataset_id"],
                           feature_snapshot=sha)
    else:
        fs = inp.get("features_snapshot")
        if not fs:
            raise PermanentError("alt_names refresh needs features_snapshot")
        rec = gb.reconcile(ctx.conn, dataset_id=inp["dataset_id"],
                           feature_snapshot=fs, alt_snapshot=sha)
    if not rec["ok"]:
        raise PermanentError(f"reconcile failed: {rec['invariants']}")
    return rec


def refresh_coverage(ctx) -> dict:
    """Optional post-reconcile coverage index update (opt-in).

    Full feature refreshes call ``coverage.build_staged`` for the new
    snapshot. Delta upserts use ``append_points`` only when the caller
    supplies ``coverage_points`` against an *existing* snapshot — never
    invents coverage for a missing build row.
    """
    inp = ctx.input or {}
    if not inp.get("update_coverage"):
        return {"skipped": True, "reason": "update_coverage not set"}
    rec = (ctx.prior_outputs or {}).get("reconcile") or {}
    if not rec.get("ok"):
        raise PermanentError("coverage stage requires successful reconcile")
    kind = inp.get("kind")
    if kind != "features":
        return {"skipped": True, "reason": "coverage only for features kind"}
    st = (ctx.prior_outputs or {}).get("stage") or {}
    sha = st.get("snapshot_sha256") or rec.get("feature_snapshot")
    if not sha:
        raise PermanentError("coverage stage missing snapshot_sha256")
    from .. import coverage
    points = inp.get("coverage_points")
    if points is not None:
        # Explicit delta path (same snapshot must already have a build).
        pts = [(float(p[0]), float(p[1]), str(p[2]) if len(p) > 2 else "")
               for p in points]
        return coverage.append_points(
            ctx.conn, layer="staged", dataset_id=inp["dataset_id"],
            snapshot_sha256=sha, points=pts,
            base_zoom=int(inp.get("base_zoom", coverage.BASE_ZOOM)))
    fc = inp.get("feature_classes")
    return coverage.build_staged(
        ctx.conn, dataset_id=inp["dataset_id"], snapshot_sha256=sha,
        adapter=inp.get("adapter", "geonames"),
        feature_classes=fc,
        base_zoom=int(inp.get("base_zoom", coverage.BASE_ZOOM)))


def refresh_pipelines() -> dict:
    from ..pipeline import stages as pst
    from ..workflow.engine import StageDef
    return {"refresh_snapshot": [
        StageDef("acquire", pst.acquire, max_attempts=3),
        StageDef("stage", refresh_stage, max_attempts=3),
        StageDef("reconcile", refresh_reconcile, max_attempts=2),
        StageDef("coverage", refresh_coverage, max_attempts=2)]}
