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
    from ..acquire.engine import acquire as do_acquire, load_card
    from ..archive.store import ArchiveStore
    from ..canonical.service import CanonicalService
    inp = ctx.input
    store = ArchiveStore(inp.get("archive_root", "data/archive"))
    # register the dataset + provider in canonical store (idempotent)
    card = load_card(inp.get("datasets_dir", "source-manifests/datasets"),
                     inp["dataset_id"])
    svc = CanonicalService(ctx.conn, actor=f"pipeline/{ctx.workflow_id}")
    svc.upsert_dataset(inp["dataset_id"], card.get("provider_id", "unknown"),
                       card)
    ctx.engine.conn.commit()
    try:
        result = do_acquire(
            inp["dataset_id"], store,
            datasets_dir=inp.get("datasets_dir", "source-manifests/datasets"),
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
    sha = result.get("sha256") or manifest.get("blob_sha256")
    return {"dataset_id": inp["dataset_id"],
            "snapshot_sha256": sha,
            "size_bytes": manifest.get("size_bytes"),
            "archive_path": result.get("path") or result.get("blob_path"),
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
        try:
            blob = store.blob_path(sha)
            if blob.is_file():
                data = blob.read_bytes()
        except Exception:  # noqa: BLE001
            data = None
        if data is None:
            for p in Path(root).rglob("*"):
                if p.is_file() and hashlib.sha256(
                        p.read_bytes()).hexdigest() == sha:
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


# ---------------- stage: map ----------------

def map_records(ctx) -> dict:
    """Apply the versioned schema mapping to staged SourceRecords and
    submit entity_create proposals (never decides them).

    Input: mapping (dict) or mapping_path (JSON file), plus extract
    output run_id. Idempotent via deterministic idempotency keys."""
    prior = ctx.prior_outputs or {}
    run_id = (prior.get("extract") or {}).get("run_id")
    if not run_id:
        raise PermanentError("map requires extract output run_id")
    inp = ctx.input
    mapping = inp.get("mapping")
    if mapping is None:
        path = inp.get("mapping_path")
        if not path:
            raise PermanentError("map requires 'mapping' or 'mapping_path'")
        mapping = json.loads(Path(path).read_text(encoding="utf-8"))
    from ..extract.mapping import load_mapping, apply_mapping
    spec = load_mapping(mapping)

    rows = ctx.conn.execute(
        "SELECT source_record_id, dataset_id, source_native_id, attributes,"
        " geometry_wkb, source_crs, axis_order, licence_domain"
        " FROM source_records WHERE run_id=%s ORDER BY source_record_id",
        (run_id,)).fetchall()
    if not rows:
        raise PermanentError(f"no source_records for run {run_id}")

    mapped_count = skipped = 0
    warnings = []
    for r in rows:
        rec = _record_dict(r)
        try:
            mapped = apply_mapping(rec, spec)
            mapped_count += 1
            warnings.extend(mapped["warnings"])
        except ValueError as exc:
            skipped += 1
            warnings.append(f"{r[2]}: {exc}")
    return {"run_id": run_id, "mapping_version": spec["mapping_version"],
            "records_mapped": mapped_count, "records_unmappable": skipped,
            "warnings": warnings[:50]}


def _record_dict(r) -> dict:
    rec = {
        "source_record_id": str(r[0]),
        "dataset_id": r[1],
        "source_native_id": r[2],
        "attributes": r[3] or {},
        "licence_domain": r[7],
        "geometry": None,
    }
    if r[4] is not None:
        rec["geometry"] = {
            "payload": bytes(r[4]).hex(),
            "payload_format": "wkb",
            "source_crs": r[5],
            "axis_order": r[6],
            "height_type": "unknown",
        }
    return rec


def _run_records(ctx, run_id: str):
    return ctx.conn.execute(
        "SELECT source_record_id, dataset_id, source_native_id, attributes,"
        " geometry_wkb, source_crs, axis_order, licence_domain"
        " FROM source_records WHERE run_id=%s ORDER BY source_record_id",
        (run_id,)).fetchall()


# ---------------- stage: match ----------------

def match_entities(ctx) -> dict:
    """Generate persisted candidate matches for the extraction run.

    Input: extract output run_id + optional match_config overrides.
    Never merges — writes candidate_matches rows only."""
    prior = ctx.prior_outputs or {}
    run_id = (prior.get("extract") or {}).get("run_id")
    if not run_id:
        raise PermanentError("match requires extract output run_id")
    from ..match.engine import MatchEngine
    eng = MatchEngine(ctx.conn, actor=f"pipeline/{ctx.workflow_id}")
    stats = eng.match_run(run_id, ctx.input.get("match_config"))
    ctx.engine.conn.commit()
    return {"run_id": run_id, **stats}


# ---------------- stage: quality ----------------

def assess_quality(ctx) -> dict:
    """Run deterministic quality rules over the extraction run and persist
    quality_assessments. Input: extract run_id + quality_profile,
    entity_class."""
    prior = ctx.prior_outputs or {}
    run_id = (prior.get("extract") or {}).get("run_id")
    if not run_id:
        raise PermanentError("quality requires extract output run_id")
    from ..quality.engine import QualityEngine
    eng = QualityEngine(ctx.conn, actor=f"pipeline/{ctx.workflow_id}")
    summary = eng.assess_run(
        run_id,
        profile_name=ctx.input.get("quality_profile", "default"),
        entity_class=ctx.input.get("entity_class"))
    ctx.engine.conn.commit()
    return {"run_id": run_id, **{k: v for k, v in summary.items()
                                 if k != "per_rule"},
            "rejects": summary["per_rule"]}


# ---------------- stage: propose ----------------

def _load_mapping(ctx):
    inp = ctx.input
    mapping = inp.get("mapping")
    if mapping is None:
        path = inp.get("mapping_path")
        if not path:
            raise PermanentError("propose requires 'mapping' or 'mapping_path'")
        mapping = json.loads(Path(path).read_text(encoding="utf-8"))
    from ..extract.mapping import load_mapping
    return load_mapping(mapping)


def submit_proposals(ctx) -> dict:
    """Map source records and submit entity_create proposals.

    Idempotent: deterministic idempotency keys mean re-runs replay
    existing proposals. agent_id ties proposals to this workflow."""
    prior = ctx.prior_outputs or {}
    run_id = (prior.get("extract") or {}).get("run_id")
    if not run_id:
        raise PermanentError("propose requires extract output run_id")
    from ..extract.mapping import apply_mapping, proposals_for_record
    from ..canonical.proposals import ProposalService
    spec = _load_mapping(ctx)
    ps = ProposalService(ctx.conn)
    agent_id = f"pipeline/{ctx.workflow_id}"
    submitted = replayed = skipped = 0
    warnings = []
    for r in _run_records(ctx, run_id):
        rec = _record_dict(r)
        try:
            mapped = apply_mapping(rec, spec)
        except ValueError as exc:
            skipped += 1
            warnings.append(f"{r[2]}: {exc}")
            continue
        warnings.extend(mapped["warnings"])
        for pspec in proposals_for_record(rec, mapped, spec):
            pspec["agent_id"] = agent_id
            try:
                res = ps.submit(**pspec)
                if res.get("idempotent_replay"):
                    replayed += 1
                else:
                    submitted += 1
            except Exception as exc:  # noqa: BLE001
                skipped += 1
                warnings.append(f"{r[2]}: submit failed: {exc}")
    ctx.engine.conn.commit()
    return {"run_id": run_id, "mapping_version": spec["mapping_version"],
            "proposals_submitted": submitted, "idempotent_replays": replayed,
            "records_skipped": skipped, "warnings": warnings[:50]}


# ---------------- stage: verify ----------------

VERIFIER_ID = "deterministic-verifier"
VERIFIER_VERSION = "1.0"


def verify_proposals(ctx) -> dict:
    """Record independent pass/fail verdicts for this workflow's pending
    proposals. The verifier re-runs the deterministic policy checks —
    a different code path than the proposer, satisfying the verdict gate
    without pretending to be a human."""
    agent_id = f"pipeline/{ctx.workflow_id}"
    rows = ctx.conn.execute(
        "SELECT proposal_id, proposal_type, payload, licence_domains,"
        " subject_refs FROM proposals WHERE agent_id=%s AND status='proposed'",
        (agent_id,)).fetchall()
    from ..canonical.proposals import ProposalService
    from ..canonical.policy import evaluate, POLICY_VERSION
    ps = ProposalService(ctx.conn)
    passed = failed = 0
    warnings = []
    for pid, ptype, payload, domains, subjects in rows:
        prop = {"proposal_id": str(pid), "proposal_type": ptype,
                "payload": payload, "licence_domains": list(domains or []),
                "subject_refs": subjects or [], "agent_id": agent_id}
        decision = evaluate(ctx.conn, prop)
        ok = decision.decision == "accept"
        try:
            ps.record_verdict(
                str(pid), VERIFIER_ID, VERIFIER_VERSION,
                "pass" if ok else "fail",
                findings=[{"decision": decision.decision,
                           "reasons": decision.reasons[:5]}],
                evidence_refs=[{"type": "policy_decision",
                                "policy_version": POLICY_VERSION}])
        except Exception as exc:  # verdict already recorded — replay ok
            warnings.append(f"verdict {pid}: {exc}")
        passed += 1 if ok else 0
        failed += 0 if ok else 1
    ctx.engine.conn.commit()
    return {"agent_id": agent_id, "verdicts_pass": passed,
            "verdicts_fail": failed, "warnings": warnings[:20]}


# ---------------- stage: decide ----------------

def decide_proposals(ctx) -> dict:
    """Run policy decisions for this workflow's proposals."""
    agent_id = f"pipeline/{ctx.workflow_id}"
    rows = ctx.conn.execute(
        "SELECT proposal_id, status FROM proposals WHERE agent_id=%s",
        (agent_id,)).fetchall()
    from ..canonical.proposals import ProposalService
    ps = ProposalService(ctx.conn)
    counts = {"accepted": 0, "rejected": 0, "quarantined": 0,
              "already_decided": 0, "failed": 0}
    for pid, status in rows:
        if status in ("accepted", "rejected", "quarantined"):
            counts["already_decided"] += 1
            continue
        try:
            ps.decide(str(pid), decided_by=f"pipeline/{ctx.workflow_id}")
            prop = ps.get_proposal(str(pid))
            st = prop["status"]
            counts[st] = counts.get(st, 0) + 1
        except Exception as exc:  # noqa: BLE001
            counts["failed"] += 1
            raise RetryableError(f"decide failed for {pid}: {exc}") from exc
    ctx.engine.conn.commit()
    return {"agent_id": agent_id, **counts}
