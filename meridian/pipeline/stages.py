"""Ingest-pipeline stage activities (M3/GEO-0005).

Each activity is idempotent: re-execution after crash/lease-loss produces
the same canonical effects because underlying stores dedup on
deterministic keys. ctx provides conn, input, prior_outputs, heartbeat.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from ..archive.store import ArchiveError
from ..observability import get_logger, incr
from ..workflow.errors import PermanentError, RetryableError

_log = get_logger(__name__)

# Bounds for legacy archive-root scan when content-addressed lookup misses.
_ARCHIVE_FALLBACK_MAX_FILES = 10_000
_ARCHIVE_FALLBACK_MAX_BYTES = 512 * 1024 * 1024
_ARCHIVE_FALLBACK_MAX_SECONDS = 30.0


def _require(ctx, *keys):
    missing = [k for k in keys if k not in (ctx.input or {})]
    if missing:
        raise PermanentError(f"workflow input missing keys: {missing}")


def _scan_archive_for_sha(root: str | Path, sha: str) -> Path | None:
    """Slow fallback: find a file under *root* whose SHA-256 matches *sha*."""
    root_path = Path(root)
    deadline = time.monotonic() + _ARCHIVE_FALLBACK_MAX_SECONDS
    files_scanned = 0
    bytes_hashed = 0
    incr("pipeline.archive_fallback_scan")
    _log.warning(
        "archive blob lookup missed sha256=%s…; scanning under %s",
        sha[:12],
        root_path,
    )
    for path in root_path.rglob("*"):
        if time.monotonic() > deadline:
            incr("pipeline.archive_fallback_scan_timeout")
            _log.warning(
                "archive fallback scan timed out after %.0fs (sha256=%s…)",
                _ARCHIVE_FALLBACK_MAX_SECONDS,
                sha[:12],
            )
            break
        if not path.is_file():
            continue
        files_scanned += 1
        if files_scanned > _ARCHIVE_FALLBACK_MAX_FILES:
            incr("pipeline.archive_fallback_scan_limit")
            _log.warning(
                "archive fallback scan stopped after %s files (sha256=%s…)",
                _ARCHIVE_FALLBACK_MAX_FILES,
                sha[:12],
            )
            break
        try:
            raw = path.read_bytes()
        except OSError as exc:
            _log.debug("archive fallback: unreadable %s: %s", path, exc)
            continue
        bytes_hashed += len(raw)
        if bytes_hashed > _ARCHIVE_FALLBACK_MAX_BYTES:
            incr("pipeline.archive_fallback_scan_limit")
            _log.warning(
                "archive fallback scan exceeded byte budget (%s bytes)",
                _ARCHIVE_FALLBACK_MAX_BYTES,
            )
            break
        if hashlib.sha256(raw).hexdigest() == sha:
            _log.info("archive fallback scan located blob at %s", path)
            incr("pipeline.archive_fallback_scan_hit")
            return path
    return None


# ---------------- stage: acquire ----------------

def acquire(ctx) -> dict:
    """Acquire the dataset snapshot into the immutable archive.

    Input: {dataset_id, archive_root?, url?, allow_http?, max_bytes?,
            ogc_collection?}
    Idempotent: archive is content-addressed; re-acquire of same bytes is a
    no-op put. Uses the M1 acquisition engine (policy-gated). When
    ``ogc_collection`` is set, paginated OGC API Features acquisition is
    used instead of a single-file download."""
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
    if inp.get("ogc_collection"):
        return _acquire_ogc(ctx, store, card)
    url_override = inp.get("url")
    unit_card = None
    if inp.get("unit_key"):
        # M9-B: a per-unit dataset is acquirable only through the unit's own
        # recorded admission; the dataset-level card never grants it.
        from ..admission.units import admitted_unit_card
        import urllib.parse as _up
        if not url_override:
            raise PermanentError("unit acquisition requires an explicit url")
        host = _up.urlparse(url_override).hostname
        if not inp.get("allow_file") and host != "www.geoboundaries.org":
            raise PermanentError(f"unit url host {host!r} is not the publisher's")
        from ..admission.units import admission_url_matches, current_admission
        adm = current_admission(ctx.conn, inp["dataset_id"], inp["unit_key"])
        admitted_url = (adm or {}).get("download_url") or ""
        if (not inp.get("allow_file")
                and not admission_url_matches(url_override, admitted_url)):
            raise PermanentError(
                f"url does not match the download URL recorded for unit "
                f"{inp['unit_key']!r} at admission")
        try:
            # allow_file fixtures bind the card to the admitted publisher URL
            # while do_acquire still reads the local override (tests only).
            bind_url = (admitted_url
                        if inp.get("allow_file") and admitted_url
                        else url_override)
            unit_card = admitted_unit_card(ctx.conn, card, inp["unit_key"],
                                           bind_url)
        except PermissionError as exc:
            raise PermanentError(f"unit not admitted: {exc}") from exc
    elif url_override:
        # licence identity comes from the card — an override must not let
        # arbitrary bytes inherit it (review 3, finding 6)
        declared = {u.get("url") for u in
                    (card.get("access", {}).get("download_urls") or [])}
        if url_override not in declared:
            raise PermanentError(
                f"url override {url_override!r} is not declared in the "
                f"dataset card's download_urls")
    try:
        result = do_acquire(
            inp["dataset_id"], store,
            datasets_dir=inp.get("datasets_dir", "source-manifests/datasets"),
            allow_http=bool(inp.get("allow_http", False)),
            allow_file=bool(inp.get("allow_file", False)),
            url_override=url_override, card=unit_card,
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


def _acquire_ogc(ctx, store, card) -> dict:
    """Paginated OGC API Features acquire for ingest_dataset."""
    from ..acquire.ogc_features import OgcAcquisitionError, acquire_ogc_collection
    from ..acquire.policy import PolicyDenied
    from ..acquire.urlsafety import UrlSafetyError
    inp = ctx.input
    collection = str(inp["ogc_collection"]).strip()
    if not collection:
        raise PermanentError("ogc_collection must be non-empty")
    bbox = inp.get("bbox")
    if bbox is not None:
        bbox = tuple(float(x) for x in bbox)
        if len(bbox) != 4:
            raise PermanentError("bbox must be west,south,east,north")
    try:
        manifest = acquire_ogc_collection(
            inp["dataset_id"], collection, store,
            datasets_dir=inp.get("datasets_dir", "source-manifests/datasets"),
            card=card,
            bbox=bbox,
            limit=int(inp.get("ogc_limit", 100)),
            timeout=float(inp.get("timeout", 60.0)),
            allow_http=bool(inp.get("allow_http", False)),
        )
    except (PolicyDenied, UrlSafetyError, OgcAcquisitionError) as exc:
        raise PermanentError(f"acquisition denied: {exc}") from exc
    except Exception as exc:
        raise RetryableError(f"acquisition failed: {exc}") from exc
    blob = manifest.get("blob") or {}
    sha = blob.get("sha256")
    if not sha:
        raise PermanentError("OGC acquisition returned no snapshot sha256")
    return {"dataset_id": inp["dataset_id"],
            "snapshot_sha256": sha,
            "size_bytes": blob.get("size_bytes"),
            "archive_path": str(store.blob_path(sha)),
            "ogc_collection": collection,
            "feature_count": manifest.get("feature_count"),
            "manifest": manifest}


# ---------------- stage: extract ----------------

def extract(ctx) -> dict:
    """Extract SourceRecords from the archived snapshot.

    Input: acquire output (snapshot_sha256, archive_path) + dataset_id,
    licence_domain, adapter (+ adapter kwargs). licence_domain is bound
    to the dataset card — caller input may not relabel rights."""
    prior = ctx.prior_outputs or {}
    acq = prior.get("acquire") or {}
    _require(ctx, "dataset_id", "licence_domain", "adapter")
    from ..acquire.engine import load_card
    from ..canonical.policy import KNOWN_LICENCE_DOMAINS
    inp = ctx.input
    card = load_card(inp.get("datasets_dir", "source-manifests/datasets"),
                     inp["dataset_id"])
    card_domain = card.get("licence_domain")
    if inp.get("unit_key"):
        # Mirror admitted_unit_card's eligibility checks: a replayed extract
        # must not run on an admission that is stale, expired, or flagged for
        # re-evaluation (review #195 / I1-1).
        from ..admission.units import current_admission, is_admission_stale
        adm = current_admission(ctx.conn, inp["dataset_id"], inp["unit_key"])
        if adm is None or adm["decision"] != "admitted":
            raise PermanentError(f"unit {inp['unit_key']!r} is not admitted")
        if adm.get("requires_re_evaluation"):
            raise PermanentError(
                f"unit {inp['unit_key']!r}: admission flagged for re-evaluation")
        if is_admission_stale(adm):
            raise PermanentError(
                f"unit {inp['unit_key']!r}: admission evidence expired at "
                f"{adm.get('expires_at')}")
        card_domain = adm["licence_domain"]
    if inp["licence_domain"] != card_domain:
        raise PermanentError(
            f"licence_domain {inp['licence_domain']!r} does not match "
            f"dataset card {card_domain!r} for {inp['dataset_id']}")
    if inp["licence_domain"] not in KNOWN_LICENCE_DOMAINS:
        raise PermanentError(
            f"unknown licence_domain {inp['licence_domain']!r}")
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
        try:
            blob = store.blob_path(sha)
            if blob.is_file():
                data = blob.read_bytes()
        except ArchiveError as exc:
            _log.warning("invalid snapshot_sha256 for extract: %s", exc)
        if data is None:
            hit = _scan_archive_for_sha(root, sha)
            if hit is not None:
                data = hit.read_bytes()
    if data is None:
        raise PermanentError(
            f"archived snapshot not found (sha256={sha}, path={path})")
    adapter = inp["adapter"]
    kwargs = dict(inp.get("adapter_kwargs") or {})
    # optional auxiliary inputs (e.g. geonames alternateNamesV2) —
    # resolved to archived blob paths, never inlined as bytes
    for role, spec in (inp.get("extra_files") or {}).items():
        ep = _resolve_archived_path(store, root, spec)
        if ep is None:
            raise PermanentError(
                f"extra_files[{role}] not found in archive")
        kwargs[f"{role}_path"] = ep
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
            "dataset_id": inp["dataset_id"], "adapter": adapter,
            "adapter_version": res.get("adapter_version"),
            "records_accepted": res["records_accepted"],
            "records_rejected": res["records_rejected"],
            "warnings": res["warnings"][:50]}


def _resolve_archived_path(store, root: str, spec: dict) -> str | None:
    """Resolve {archive_path|snapshot_sha256} to a filesystem path."""
    path = spec.get("archive_path")
    if path and Path(path).is_file():
        return str(path)
    sha = spec.get("snapshot_sha256")
    if not sha:
        return None
    try:
        blob = store.blob_path(sha)
        if blob.is_file():
            return str(blob)
    except ArchiveError as exc:
        _log.warning("invalid snapshot_sha256 for extra_files: %s", exc)
        return None
    hit = _scan_archive_for_sha(root, sha)
    return str(hit) if hit is not None else None


# ---------------- stage: extract (regional promotion) ----------------

def materialize_region_stage(ctx) -> dict:
    """First stage of ``promote_region``: derive region-scoped staged
    records from bulk-staged snapshots (see ingest/region.py). Plays the
    role of ``extract`` for scoping; licence_domain is bound to the
    dataset card exactly like the normal extract stage."""
    _require(ctx, "dataset_id", "licence_domain", "feature_snapshot",
             "countries")
    from ..acquire.engine import load_card
    from ..canonical.policy import KNOWN_LICENCE_DOMAINS
    from ..ingest import region as reg
    inp = ctx.input
    card = load_card(inp.get("datasets_dir", "source-manifests/datasets"),
                     inp["dataset_id"])
    if inp["licence_domain"] != card.get("licence_domain"):
        raise PermanentError(
            f"licence_domain {inp['licence_domain']!r} does not match "
            f"dataset card {card.get('licence_domain')!r}")
    if inp["licence_domain"] not in KNOWN_LICENCE_DOMAINS:
        raise PermanentError(
            f"unknown licence_domain {inp['licence_domain']!r}")
    try:
        out = reg.materialize_region(
            ctx.conn, dataset_id=inp["dataset_id"],
            feature_snapshot=inp["feature_snapshot"],
            alt_snapshot=inp.get("alt_snapshot"),
            licence_domain=inp["licence_domain"],
            countries=list(inp["countries"]),
            feature_classes=inp.get("feature_classes"),
            min_population=inp.get("min_population"),
            actor=f"pipeline/{ctx.workflow_id}")
    except ValueError as exc:
        raise PermanentError(str(exc)) from exc
    if not out["records_in_region"]:
        raise PermanentError(
            f"region {inp['countries']} has no staged features for "
            f"snapshot {inp['feature_snapshot'][:12]} — run `ingest "
            "geonames` first")
    ctx.engine.conn.commit()
    return out


# ---------------- stage: map ----------------

def map_records(ctx) -> dict:
    """Apply the versioned schema mapping to staged SourceRecords and
    submit entity_create proposals (never decides them).

    Input: mapping (dict) or mapping_path (JSON file). Idempotent via
    deterministic idempotency keys. Records are scoped by extraction
    identity (dataset+snapshot+adapter), not run_id — a retried extract
    mints a new run_id that owns zero rows (dedup keeps the first run's)."""
    inp = ctx.input
    mapping = inp.get("mapping")
    if mapping is None:
        path = inp.get("mapping_path")
        if not path:
            raise PermanentError("map requires 'mapping' or 'mapping_path'")
        mapping = json.loads(Path(path).read_text(encoding="utf-8"))
    from ..extract.mapping import load_mapping, apply_mapping
    spec = load_mapping(mapping)

    rows = _scope_records(ctx)
    if not rows:
        raise PermanentError("no source_records for extraction scope")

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
    return {"mapping_version": spec["mapping_version"],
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


def _extraction_scope(ctx) -> dict:
    """Identity of 'the records this extraction produced'.

    source_records dedup keeps the FIRST run's run_id, so a retried
    extract stage mints a fresh run_id that owns zero rows. Downstream
    stages must therefore scope by (dataset, snapshot, adapter,
    adapter_version) — not by the run_id of the latest attempt."""
    inp = ctx.input
    ex = (ctx.prior_outputs or {}).get("extract") or {}
    return {"dataset_id": inp.get("dataset_id") or ex.get("dataset_id"),
            "snapshot_sha256": ex.get("snapshot_sha256"),
            "adapter": inp.get("adapter") or ex.get("adapter"),
            "adapter_version": ex.get("adapter_version")}


def _scope_records(ctx) -> list:
    scope = _extraction_scope(ctx)
    if not all(scope.values()):
        raise PermanentError(
            "cannot resolve extraction scope (need dataset_id, "
            "snapshot_sha256, adapter, adapter_version from extract output)")
    return ctx.conn.execute(
        "SELECT source_record_id, dataset_id, source_native_id, attributes,"
        " geometry_wkb, source_crs, axis_order, licence_domain"
        " FROM source_records WHERE dataset_id=%s AND snapshot_sha256=%s"
        "   AND adapter=%s AND adapter_version=%s"
        " ORDER BY source_record_id",
        (scope["dataset_id"], scope["snapshot_sha256"], scope["adapter"],
         scope["adapter_version"])).fetchall()


def _scope_run_ids(ctx) -> list[str]:
    scope = _extraction_scope(ctx)
    if not all(scope.values()):
        raise PermanentError("cannot resolve extraction scope")
    return [str(r[0]) for r in ctx.conn.execute(
        "SELECT DISTINCT run_id FROM source_records WHERE dataset_id=%s"
        " AND snapshot_sha256=%s AND adapter=%s AND adapter_version=%s",
        (scope["dataset_id"], scope["snapshot_sha256"], scope["adapter"],
         scope["adapter_version"])).fetchall()]


# ---------------- stage: match ----------------

def match_entities(ctx) -> dict:
    """Generate persisted candidate matches for the extraction scope.

    Records may span multiple run_ids (a crashed run leaves partial rows
    owned by it; the retry owns the rest) — match each owning run and
    merge stats. Never merges entities — candidate_matches rows only."""
    run_ids = _scope_run_ids(ctx)
    if not run_ids:
        raise PermanentError("match: no source_records for extraction scope")
    from ..match.engine import MatchEngine
    eng = MatchEngine(ctx.conn, actor=f"pipeline/{ctx.workflow_id}")
    merged: dict = {"run_ids": run_ids, "records": 0,
                    "candidates_written": 0, "skipped_existing": 0,
                    "possible": 0, "strong": 0, "no_match": 0}
    for rid in run_ids:
        stats = eng.match_run(rid, ctx.input.get("match_config"))
        for k in ("records", "candidates_written", "skipped_existing",
                  "possible", "strong", "no_match"):
            merged[k] += stats.get(k, 0)
    ctx.engine.conn.commit()
    return merged


# ---------------- stage: quality ----------------

def assess_quality(ctx) -> dict:
    """Run deterministic quality rules over the extraction scope and
    persist quality_assessments. quality_profile, entity_class from input.
    Per-run rules (e.g. duplicate_detection) run once per owning run."""
    run_ids = _scope_run_ids(ctx)
    if not run_ids:
        raise PermanentError("quality: no source_records for scope")
    from ..quality.engine import QualityEngine
    eng = QualityEngine(ctx.conn, actor=f"pipeline/{ctx.workflow_id}")
    merged = {"run_ids": run_ids, "records": 0,
              "outcomes": {"pass": 0, "warning": 0, "reject": 0,
                           "quarantine": 0},
              "per_rule": {}}
    for rid in run_ids:
        summary = eng.assess_run(
            rid,
            profile_name=ctx.input.get("quality_profile", "default"),
            entity_class=ctx.input.get("entity_class"))
        merged["records"] += summary.get("records", 0)
        for k, v in (summary.get("outcomes") or {}).items():
            merged["outcomes"][k] = merged["outcomes"].get(k, 0) + v
        for rule, counts in (summary.get("per_rule") or {}).items():
            slot = merged["per_rule"].setdefault(
                rule, {"pass": 0, "warning": 0, "reject": 0,
                       "quarantine": 0})
            for k, v in counts.items():
                slot[k] = slot.get(k, 0) + v
    ctx.engine.conn.commit()
    return {**merged, "rejects": merged["per_rule"]}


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
    existing proposals. agent_id ties proposals to this workflow.
    Deterministic per-record errors (DomainError/Conflict) skip the
    record; anything else is transient and fails the stage for retry —
    a stage must not 'succeed' having submitted nothing."""
    from ..canonical.service import Conflict, DomainError
    from ..extract.mapping import apply_mapping, proposals_for_record
    from ..canonical.proposals import ProposalService
    spec = _load_mapping(ctx)
    ps = ProposalService(ctx.conn)
    agent_id = f"pipeline/{ctx.workflow_id}"
    submitted = replayed = skipped = 0
    warnings = []
    for r in _scope_records(ctx):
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
            except (DomainError, Conflict) as exc:
                skipped += 1
                warnings.append(f"{r[2]}: submit rejected: {exc}")
            except Exception as exc:  # noqa: BLE001 — transient → retry
                raise RetryableError(
                    f"proposal submit failed transiently for {r[2]}: "
                    f"{exc}") from exc
    ctx.engine.conn.commit()
    if not submitted and not replayed and skipped:
        raise PermanentError(
            f"propose submitted 0 proposals ({skipped} records skipped)")
    return {"mapping_version": spec["mapping_version"],
            "proposals_submitted": submitted, "idempotent_replays": replayed,
            "records_skipped": skipped, "warnings": warnings[:50]}


# ---------------- stage: verify ----------------

VERIFIER_ID = "deterministic-verifier"
VERIFIER_VERSION = "1.0"
VERDICT_BATCH = 500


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
    passed = failed = recorded = 0
    pending: list[dict] = []

    def flush() -> int:
        # A refused write must fail the stage: committing an aborted
        # transaction rolls back silently and would lose every verdict.
        try:
            new = ps.record_verdicts(pending, verifier_id=VERIFIER_ID,
                                     verifier_version=VERIFIER_VERSION)
        except Exception as exc:
            raise RetryableError(f"verdict write failed: {exc}") from exc
        pending.clear()
        return new

    for pid, ptype, payload, domains, subjects in rows:
        prop = {"proposal_id": str(pid), "proposal_type": ptype,
                "payload": payload, "licence_domains": list(domains or []),
                "subject_refs": subjects or [], "agent_id": agent_id}
        decision = evaluate(ctx.conn, prop)
        ok = decision.decision == "accept"
        pending.append({
            "proposal_id": str(pid), "verdict": "pass" if ok else "fail",
            "findings": [{"decision": decision.decision,
                          "reasons": decision.reasons[:5]}],
            "evidence_refs": [{"type": "policy_decision",
                               "policy_version": POLICY_VERSION}]})
        passed += 1 if ok else 0
        failed += 0 if ok else 1
        if len(pending) >= VERDICT_BATCH:
            recorded += flush()
    recorded += flush()
    ctx.engine.conn.commit()
    replayed = len(rows) - recorded
    warnings = ([f"{replayed} proposals already had a verdict from "
                 f"{VERIFIER_ID}@{VERIFIER_VERSION}; the first verdict stands"]
                if replayed else [])
    return {"agent_id": agent_id, "verdicts_pass": passed,
            "verdicts_fail": failed, "verdicts_replayed": replayed,
            "warnings": warnings}


# ---------------- stage: decide ----------------

def decide_proposals(ctx) -> dict:
    """Run policy decisions for this workflow's proposals."""
    agent_id = f"pipeline/{ctx.workflow_id}"
    rows = ctx.conn.execute(
        "SELECT proposal_id, status FROM proposals WHERE agent_id=%s",
        (agent_id,)).fetchall()
    from ..canonical.proposals import ProposalService
    from ..canonical.service import Conflict, DomainError
    ps = ProposalService(ctx.conn)
    counts = {"accepted": 0, "rejected": 0, "quarantined": 0,
              "already_decided": 0, "failed": 0}
    warnings = []
    for pid, status in rows:
        if status in ("accepted", "rejected", "quarantined"):
            counts["already_decided"] += 1
            continue
        try:
            res = ps.decide(str(pid), decided_by=f"pipeline/{ctx.workflow_id}")
            # an idempotent replay reports no proposal_status — read it back
            st = res.get("proposal_status")
            if st is None:
                st = (ps.get_proposal(str(pid)) or {})["status"]
            counts[st] = counts.get(st, 0) + 1
        except (DomainError, Conflict) as exc:
            # deterministic per-proposal failure — record and continue;
            # earlier proposals already committed independently
            counts["failed"] += 1
            warnings.append(f"{pid}: {exc}")
        except Exception as exc:  # noqa: BLE001 — transient → retry stage
            raise RetryableError(
                f"decide failed transiently for {pid}: {exc}") from exc
    ctx.engine.conn.commit()
    if counts["failed"] and not any(
            counts.get(s) for s in ("accepted", "rejected", "quarantined")):
        raise PermanentError(
            f"decide failed for all proposals: {warnings[:3]}")
    return {"agent_id": agent_id, **counts, "warnings": warnings[:20]}
