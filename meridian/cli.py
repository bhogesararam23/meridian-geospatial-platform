"""Meridian CLI — offline-capable pipeline commands.

Usage:
    python -m meridian profile <file>...
    python -m meridian archive verify [--root DIR]
    python -m meridian archive list [--root DIR]
    python -m meridian archive inventory [--root DIR]
    python -m meridian archive stat <sha256> [--root DIR]
    python -m meridian archive has <sha256> [--root DIR]
    python -m meridian archive purge-tmp [--root DIR] [--dry-run]
    python -m meridian archive verify-blobs <sha256>... [--root DIR]
    python -m meridian archive put <file> [--root DIR]
    python -m meridian acquire <dataset-id> [--root DIR] [--allow-http]
                                 [--max-bytes N] [--opener urllib|file]
    python -m meridian acquire-ogc <dataset-id> <collection-id> [--root DIR]
    python -m meridian eligibility [--dataset-id ID]

`acquire` performs a real network fetch unless --opener file is used with a
file:// URL (development only). All commands are safe to run offline except
`acquire` with the default urllib opener.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .acquire.downloader import DownloadError, DownloadTooLarge
from .acquire.engine import DATASETS_DIR, AcquisitionError, acquire, load_card
from .acquire.policy import PolicyDenied, check_eligibility
from .acquire.urlsafety import UrlSafetyError
from .archive.store import ArchiveStore, ArchiveError
from .profiler.profiler import profile_file

DEFAULT_ROOT = Path("data/archive")


def _store(root: str) -> ArchiveStore:
    return ArchiveStore(root)


def cmd_profile(args) -> int:
    rc = 0
    for f in args.files:
        rep = profile_file(f)
        print(json.dumps(rep, indent=2, sort_keys=True))
        if rep.get("confidence") == "none":
            rc = 1
    return rc


def cmd_archive_verify(args) -> int:
    store = _store(args.root)
    rep = store.verify()
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep["ok"] else 1


def cmd_archive_list(args) -> int:
    """List on-disk CAS blobs (no re-hash). For integrity use ``verify``."""
    store = _store(args.root)
    rep = store.list_blobs()
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


def cmd_archive_inventory(args) -> int:
    """Fast ledger↔disk inventory (no content re-hash)."""
    store = _store(args.root)
    rep = store.inventory()
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


def cmd_archive_stat(args) -> int:
    """Stat a single CAS blob by sha256 (no re-hash)."""
    store = _store(args.root)
    try:
        rep = store.stat(args.sha256)
    except ArchiveError as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 1
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0


def cmd_archive_has(args) -> int:
    """Existence check for a CAS blob (no re-hash). Always exit 0 on success."""
    store = _store(args.root)
    exists = store.has(args.sha256)
    print(json.dumps({
        "ok": True, "sha256": args.sha256, "exists": exists,
    }, indent=2, sort_keys=True))
    return 0


def cmd_archive_purge_tmp(args) -> int:
    """Remove ``.tmp-`` crash leftovers under the blob tree."""
    store = _store(args.root)
    rep = store.purge_tmp(dry_run=bool(args.dry_run))
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


def cmd_archive_incoming_staleness(args) -> int:
    """Age report for interrupted put leftovers (never deletes)."""
    store = _store(args.root)
    rep = store.incoming_staleness_report(grace_s=float(args.grace_s))
    print(json.dumps(rep, indent=2, sort_keys=True, default=str))
    return 0


def cmd_archive_gc(args) -> int:
    """Reference-safe GC of unreferenced CAS blobs (default dry-run)."""
    store = _store(args.root)
    protect = set(args.protect or [])
    if args.protect_json:
        from .archive.gc_protect import (
            protect_set_from_generation_stats,
            protect_set_from_records,
            sha_from_record,
        )
        raw = Path(args.protect_json).read_text(encoding="utf-8")
        doc = json.loads(raw)
        if isinstance(doc, list):
            protect |= protect_set_from_records(doc)
        elif isinstance(doc, dict):
            if "records" in doc and isinstance(doc["records"], list):
                protect |= protect_set_from_records(doc["records"])
            elif "stats" in doc and isinstance(doc["stats"], dict):
                protect |= protect_set_from_generation_stats(doc["stats"])
            else:
                # generation-stats shape or single locator
                protect |= protect_set_from_generation_stats(doc)
                protect |= sha_from_record(doc)
    if args.protect_active_routing:
        from meridian.db import connect
        from .archive.gc_protect import protect_set_from_active_routing
        protect |= protect_set_from_active_routing(connect())
    if getattr(args, "protect_catalogue", None):
        from .archive.gc_protect import protect_set_from_catalogue
        protect |= protect_set_from_catalogue(args.protect_catalogue)
    rep = store.gc_unreferenced(
        dry_run=not bool(args.execute),
        protect_sha256=protect,
        min_age_s=float(args.min_age_s),
    )
    rep["protect_count"] = len(protect)
    print(json.dumps(rep, indent=2, sort_keys=True))
    if getattr(args, "text_report", False):
        from .archive.gc_report import format_gc_report
        print(format_gc_report(rep), end="")
    return 0 if rep.get("ok") else 1


def cmd_archive_retention_plan(args) -> int:
    """Emit a dry-run CAS retention / GC plan (no deletion)."""
    from .archive import retention as R

    records = None
    if args.protect_json:
        doc = json.loads(Path(args.protect_json).read_text(encoding="utf-8"))
        if isinstance(doc, list):
            records = doc
        elif isinstance(doc, dict):
            records = doc.get("records") or doc.get("artifacts") or [doc]
    plan = R.plan_gc(
        retention_days=args.retention_days,
        grace_s=args.grace_s,
        records=records,
        catalogue_path=args.protect_catalogue,
        protect_active_routing=not args.no_protect_active_routing,
    )
    print(json.dumps(plan, indent=2, sort_keys=True))
    if args.text_report:
        print(R.summarize_plan(plan), end="")
    return 0


def cmd_archive_gc_protect_dump(args) -> int:
    """Dump protect digests/records from ACTIVE routing generation stats."""
    from meridian.db import connect
    from .archive.gc_protect import (
        protect_set_from_generation_stats,
        records_from_generation_stats,
    )
    conn = connect()
    rows = conn.execute(
        "SELECT generation_id, stats FROM routing_graph_generations"
        " WHERE status='active'"
    ).fetchall()
    records = []
    protect: set[str] = set()
    for gid, stats in rows:
        if isinstance(stats, str):
            try:
                stats = json.loads(stats)
            except json.JSONDecodeError:
                continue
        recs = records_from_generation_stats(stats)
        for r in recs:
            r = dict(r)
            r["generation_id"] = gid
            records.append(r)
        protect |= protect_set_from_generation_stats(stats)
    doc = {
        "ok": True,
        "active_generations": len(rows),
        "protect": sorted(protect),
        "records": records,
    }
    text = json.dumps(doc, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


def cmd_archive_verify_blobs(args) -> int:
    """Batch re-hash CAS blobs by sha256 (capped at 256)."""
    store = _store(args.root)
    try:
        rep = store.verify_blobs(list(args.sha256))
    except ArchiveError as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 1
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


def cmd_archive_catalogue_verify(args) -> int:
    """Verify routing artefact catalogue digests against the CAS store."""
    from .archive.store import ArchiveStore
    from .routing.catalogue import (
        store_orphans_vs_catalogue,
        verify_against_store,
        verify_catalogue_content,
    )
    store = ArchiveStore(args.root)
    if getattr(args, "orphans", False):
        blobs = store.list_blobs()
        shas = [
            e["sha256"]
            for e in (blobs.get("listing") or [])
            if isinstance(e, dict) and isinstance(e.get("sha256"), str)
        ]
        print(json.dumps(
            store_orphans_vs_catalogue(args.catalogue, shas),
            indent=2, sort_keys=True))
        return 0
    if getattr(args, "rehash", False):
        rep = verify_catalogue_content(
            args.catalogue, store,
            sample_limit=int(getattr(args, "sample_limit", 32) or 32),
            include_retired=bool(getattr(args, "include_retired", False)),
        )
    else:
        rep = verify_against_store(args.catalogue, store)
    print(json.dumps(rep, indent=2, sort_keys=True, default=str))
    return 0 if rep.get("ok") else 1


def cmd_archive_partition_set_ready(args) -> int:
    """ADR-0018 partition_set stitch readiness (CAS presence only)."""
    from .archive.store import ArchiveStore
    from .routing.partition_set_load import stitch_readiness
    store = ArchiveStore(args.root)
    rep = stitch_readiness(
        args.catalogue,
        store,
        partition_set_sha256=getattr(args, "sha256", None) or None,
    )
    print(json.dumps(rep, indent=2, sort_keys=True, default=str))
    return 0 if rep.get("ready") else 1


def cmd_archive_stream_verify(args) -> int:
    """Stream-hash a filesystem path and compare to an expected digest."""
    from .archive.stream_verify import verify_path, verify_prefix
    try:
        if getattr(args, "prefix_length", None):
            rep = verify_prefix(
                args.path, args.expected_sha256,
                length=int(args.prefix_length),
                chunk=int(args.chunk),
            )
        else:
            rep = verify_path(args.path, args.expected_sha256,
                              chunk=int(args.chunk))
    except (OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 1
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


def cmd_archive_multipart_resume(args) -> int:
    """Assess truncated multipart downloads for safe resume (never fetches)."""
    from .archive.stream_verify import multipart_resume_status
    try:
        rep = multipart_resume_status(
            args.path,
            expected_size=int(args.expected_size),
            expected_sha256=getattr(args, "expected_sha256", None) or None,
            prefix_sha256=getattr(args, "prefix_sha256", None) or None,
            prefix_length=(
                int(args.prefix_length)
                if getattr(args, "prefix_length", None) else None),
            chunk=int(args.chunk),
        )
    except (OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 1
    print(json.dumps(rep, indent=2, sort_keys=True, default=str))
    return 0 if rep.get("ok") or rep.get("resumeable") else 1


def cmd_archive_read_range(args) -> int:
    """Partial CAS blob read; writes bytes to --out or stdout.buffer."""
    import base64
    store = _store(args.root)
    try:
        rep = store.read_range(
            args.sha256, offset=int(args.offset),
            length=None if args.length is None else int(args.length))
    except ArchiveError as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 1
    data = rep.pop("data")
    meta = {k: v for k, v in rep.items()}
    if args.out:
        Path(args.out).write_bytes(data)
        meta["out"] = args.out
        print(json.dumps(meta, indent=2, sort_keys=True))
    elif args.base64:
        meta["data_base64"] = base64.b64encode(data).decode("ascii")
        print(json.dumps(meta, indent=2, sort_keys=True))
    else:
        print(json.dumps(meta, indent=2, sort_keys=True), flush=True)
        sys.stdout.buffer.write(data)
    return 0


def cmd_archive_integrity_audit(args) -> int:
    """Inventory + capped digest sample (non-destructive)."""
    store = _store(args.root)
    rep = store.integrity_audit(sample_limit=int(args.sample_limit))
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


def cmd_archive_put(args) -> int:
    store = _store(args.root)
    rep = store.put_file(args.file, meta={"cli": "archive put"})
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0


def _file_opener(path_map: dict):
    """Opener that serves local files for file:// URLs (dev/test only).

    Uses urlsafety.validate_url(allow_file=True) so path normalization
    (incl. Windows drive letters) is identical to the safety layer's.
    """
    from .acquire.urlsafety import validate_url

    class _S:
        def __init__(self, fh):
            self._fh = fh
            self.status = 200

        def read(self, n=-1):
            return self._fh.read(n)

        def close(self):
            self._fh.close()

    def opener(url: str, timeout: float):
        info = validate_url(url, allow_file=True)
        p = Path(info["file_path"])
        if not p.is_file():
            raise FileNotFoundError(url)
        return _S(open(p, "rb")), {"Content-Type": "application/octet-stream"}
    return opener


def cmd_acquire_schedule(args) -> int:
    """Plan a bounded acquire ticket batch (no network; policy stays elsewhere)."""
    from .acquire.leases import FileLeaseManager
    from .acquire.scheduler import AcquireScheduler
    from .acquire.worker_loop import echo_worker, run_ticket_file

    rate_table = None
    if args.rate_table:
        rate_table = json.loads(Path(args.rate_table).read_text(encoding="utf-8"))

    if args.sub == "worker-plan":
        print(json.dumps(run_ticket_file(
            args.tickets_json,
            echo_worker,
            lease_dir=args.leases,
            owner=args.owner,
            idempo_path=args.idempo,
            rate_table=rate_table,
            max_inflight=args.max_inflight,
            lease_ttl_s=args.lease_ttl,
            plan_only=True,
        ), indent=2))
        return 0

    if args.sub == "worker-echo":
        # Dev/test only — echoes tickets through the scheduler (no network).
        from .acquire.scheduler import summarize_run_metrics
        rep = run_ticket_file(
            args.tickets_json,
            echo_worker,
            lease_dir=args.leases,
            owner=args.owner,
            idempo_path=args.idempo,
            rate_table=rate_table,
            max_inflight=args.max_inflight,
            lease_ttl_s=args.lease_ttl,
            plan_only=False,
        )
        if isinstance(rep, dict) and "results" in rep:
            rep = {**rep, "metrics": summarize_run_metrics(rep)}
        print(json.dumps(rep, indent=2))
        return 0

    tickets = json.loads(Path(args.tickets_json).read_text(encoding="utf-8"))
    if isinstance(tickets, dict) and "tickets" in tickets:
        tickets = tickets["tickets"]
    if not isinstance(tickets, list):
        print(json.dumps({
            "error": "tickets_json must be a list or {tickets: [...]}",
        }))
        return 2
    sched = AcquireScheduler(
        FileLeaseManager(args.leases, default_ttl_s=args.lease_ttl),
        owner=args.owner,
        max_inflight=args.max_inflight,
        idempo_path=args.idempo,
        rate_table=rate_table,
        lease_ttl_s=args.lease_ttl,
    )
    if args.sub == "plan":
        print(json.dumps(sched.plan(tickets), indent=2))
        return 0
    print(json.dumps({"error": f"unknown sub {args.sub}"}))
    return 2


def cmd_acquire(args) -> int:
    store = _store(args.root)
    allow_file = args.opener == "file"
    opener = _file_opener({}) if allow_file else None
    try:
        result = acquire(args.dataset_id, store, allow_http=args.allow_http,
                         allow_file=allow_file, url_override=args.url,
                         max_bytes=args.max_bytes, timeout=args.timeout,
                         opener=opener)
    except PolicyDenied as e:
        print(json.dumps({"denied": True, "dataset_id": e.dataset_id,
                          "reasons": e.reasons}, indent=2))
        return 2
    except (AcquisitionError, ArchiveError, UrlSafetyError, DownloadError,
            DownloadTooLarge, OSError) as e:
        print(json.dumps({"error": str(e)}, indent=2))
        return 1
    print(json.dumps(result["manifest"], indent=2, sort_keys=True))
    return 0


def cmd_acquire_ogc(args) -> int:
    from .acquire.ogc_features import OgcAcquisitionError, acquire_ogc_collection
    store = _store(args.root)
    try:
        manifest = acquire_ogc_collection(
            args.dataset_id, args.collection_id, store,
            limit=args.limit, timeout=args.timeout,
            allow_http=args.allow_http)
    except PolicyDenied as e:
        print(json.dumps({"denied": True, "dataset_id": e.dataset_id,
                          "reasons": e.reasons}, indent=2))
        return 2
    except (OgcAcquisitionError, AcquisitionError, ArchiveError, UrlSafetyError,
            DownloadError, DownloadTooLarge, OSError, ValueError) as e:
        print(json.dumps({"error": str(e)}, indent=2))
        return 1
    print(json.dumps(manifest, indent=2, sort_keys=True, default=str))
    return 0


def cmd_route_verify(args) -> int:
    """Routing differential verification plan / compose (no invented geometry)."""
    from .routing import verification_suite as VS

    def _load_rows(path: str | None):
        if not path:
            return None
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(doc, dict) and "rows" in doc:
            doc = doc["rows"]
        if not isinstance(doc, list):
            raise ValueError(f"{path} must be a JSON list or {{rows:[...]}}")
        return doc

    if args.sub == "plan":
        print(json.dumps(VS.empty_plan(), indent=2, sort_keys=True))
        return 0
    if args.sub == "compose":
        try:
            rep = VS.compose(
                turn_rows=_load_rows(args.turn_json),
                oneway_rows=_load_rows(args.oneway_json),
                disconnected_rows=_load_rows(args.disconnected_json),
                map_match_results=_load_rows(
                    getattr(args, "map_match_json", None)),
                alternatives_results=_load_rows(
                    getattr(args, "alternatives_json", None)),
            )
        except (OSError, ValueError, json.JSONDecodeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, indent=2))
            return 2
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep.get("ok") else 1
    print(json.dumps({"error": f"unknown sub {args.sub}"}))
    return 2


def cmd_geo_compute(args) -> int:
    """XYZ region planning / point assignment (no global-in-RAM)."""
    from .geo_compute import (
        assign_points_to_regions,
        plan_xyz_regions,
        region_balance,
        regions_for_bbox,
        regions_for_point,
    )
    from .geo_compute.spatial_shard import (
        plan_spatial_shards,
        summarize_shard_balance,
    )
    from .geo_compute.hierarchical_index import (
        dirty_ancestors,
        plan_hierarchy,
    )

    if args.sub == "plan-regions":
        try:
            west, south, east, north = (
                float(x) for x in args.bbox.split(","))
            rep = plan_xyz_regions(
                base_zoom=args.base_zoom,
                west=west, south=south, east=east, north=north,
                max_regions=args.max_regions,
            )
        except (ValueError, TypeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, indent=2))
            return 2
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep.get("ok") else 1
    if args.sub == "plan-shards":
        try:
            west, south, east, north = (
                float(x) for x in args.bbox.split(","))
            rep = plan_spatial_shards(
                base_zoom=args.base_zoom,
                west=west, south=south, east=east, north=north,
                max_regions_per_shard=args.max_regions_per_shard,
                max_regions=args.max_regions,
                max_shards=args.max_shards,
            )
            rep = {**rep, "balance": summarize_shard_balance(rep)}
        except (ValueError, TypeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, indent=2))
            return 2
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep.get("ok") else 1
    if args.sub == "plan-hierarchy":
        try:
            raw = json.loads(Path(args.regions_json).read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                ids = raw.get("region_ids") or raw.get("regions") or []
            else:
                ids = raw
            if not isinstance(ids, list):
                raise ValueError("regions JSON must be a list or {region_ids:[...]}")
            # Allow list of strings or objects with region_id
            region_ids = []
            for item in ids:
                if isinstance(item, str):
                    region_ids.append(item)
                elif isinstance(item, dict) and item.get("region_id"):
                    region_ids.append(str(item["region_id"]))
            rep = plan_hierarchy(
                region_ids,
                include_children=bool(args.include_children),
                max_nodes=args.max_nodes,
            )
            if args.dirty_ancestors:
                rep = {**rep, "dirty_ancestors": dirty_ancestors(region_ids)}
        except (OSError, ValueError, json.JSONDecodeError, TypeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, indent=2))
            return 2
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep.get("ok") else 1
    if args.sub == "assign-points":
        try:
            doc = json.loads(Path(args.points_json).read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                pts = doc.get("points") or doc.get("rows") or []
            else:
                pts = doc
            if not isinstance(pts, list):
                raise ValueError("points JSON must be a list or {points:[...]}")
            asg = assign_points_to_regions(pts, base_zoom=args.base_zoom)
            bal = region_balance(asg.get("assignments") or {})
            rep = {**asg, "balance": bal}
        except (OSError, ValueError, json.JSONDecodeError, TypeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, indent=2))
            return 2
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep.get("ok") else 1
    if args.sub == "regions-for-bbox":
        try:
            west, south, east, north = (
                float(x) for x in args.bbox.split(","))
            rep = regions_for_bbox(
                base_zoom=args.base_zoom,
                west=west, south=south, east=east, north=north,
                max_regions=args.max_regions,
            )
        except (ValueError, TypeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, indent=2))
            return 2
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep.get("ok") else 1
    if args.sub == "regions-for-point":
        try:
            lon, lat = (float(x) for x in args.point.split(","))
            rep = regions_for_point(
                base_zoom=args.base_zoom, lon=lon, lat=lat)
        except (ValueError, TypeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, indent=2))
            return 2
        print(json.dumps(rep, indent=2, sort_keys=True))
        return 0 if rep.get("ok") else 1
    print(json.dumps({"error": f"unknown sub {args.sub}"}))
    return 2


def cmd_job_protocol(args) -> int:
    """Validate / mint / transition acquire job tickets (no message bus)."""
    from .acquire import job_protocol as JP

    try:
        if args.sub == "new":
            payload = {}
            if args.payload_json:
                payload = json.loads(
                    Path(args.payload_json).read_text(encoding="utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("payload JSON must be an object")
            t = JP.new_ticket(
                kind=args.kind,
                payload=payload,
                dataset_id=args.dataset_id,
                max_attempts=args.max_attempts,
                retry_budget_s=args.retry_budget_s,
                idempotency_key=args.idempotency_key,
            )
            if args.out:
                wr = JP.write_ticket(args.out, t)
                if not wr["ok"]:
                    print(json.dumps(wr, indent=2))
                    return 2
            print(json.dumps(t, indent=2, sort_keys=True))
            return 0
        if args.sub == "validate":
            loaded = JP.read_ticket(args.ticket_json)
            print(json.dumps(loaded, indent=2, sort_keys=True))
            return 0 if loaded.get("ok") else 1
        if args.sub == "fail":
            loaded = JP.read_ticket(args.ticket_json)
            if not loaded.get("ok"):
                print(json.dumps(loaded, indent=2, sort_keys=True))
                return 1
            t = JP.mark_failed(loaded["ticket"], args.error)
            if args.out:
                JP.write_ticket(args.out, t)
            if t.get("status") == "dead_letter" and args.dlq:
                JP.append_dead_letter(args.dlq, t)
            print(json.dumps(t, indent=2, sort_keys=True))
            return 0
        if args.sub == "dlq-plan":
            from .acquire.dlq_plan import plan_dlq_actions
            tickets = []
            root = Path(args.ticket_dir)
            if not root.is_dir():
                raise ValueError(f"ticket_dir not a directory: {root}")
            for p in sorted(root.glob(args.glob)):
                loaded = JP.read_ticket(p)
                if loaded.get("ok") and loaded.get("ticket"):
                    tickets.append(loaded["ticket"])
            rep = plan_dlq_actions(
                tickets,
                allow_replay=bool(args.allow_replay),
                require_owner_ack=not bool(args.allow_replay),
            )
            print(json.dumps(rep, indent=2, sort_keys=True))
            return 0
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 2
    print(json.dumps({"error": f"unknown sub {args.sub}"}))
    return 2


def cmd_worker_registry(args) -> int:
    """File-based acquire worker heartbeats (no message bus)."""
    from .acquire.worker_registry import WorkerRegistry

    reg = WorkerRegistry(args.root, default_ttl_s=args.ttl)
    try:
        if args.sub == "register":
            caps = args.capability or []
            rep = reg.register(args.worker_id, capabilities=caps, ttl_s=args.ttl)
        elif args.sub == "heartbeat":
            rep = reg.heartbeat(args.worker_id, ttl_s=args.ttl)
        elif args.sub == "unregister":
            rep = reg.unregister(args.worker_id)
        elif args.sub == "list":
            rep = reg.list_workers()
        elif args.sub == "purge-stale":
            rep = reg.purge_stale(dry_run=not args.apply)
        else:
            print(json.dumps({"error": f"unknown sub {args.sub}"}))
            return 2
    except (OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 2
    print(json.dumps(rep, indent=2, sort_keys=True, default=str))
    return 0 if rep.get("ok") else 1


def cmd_search_relevance(args) -> int:
    """Offline fixture relevance scoring (not live A/B traffic)."""
    from .search import relevance_eval as RE

    try:
        doc = json.loads(Path(args.cases_json).read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            cases = doc.get("cases") or doc.get("queries") or []
        else:
            cases = doc
        if not isinstance(cases, list):
            raise ValueError("cases JSON must be a list or {cases:[...]}")
        ks = tuple(int(x) for x in args.ks.split(",")) if args.ks else (1, 5, 10)
        rep = RE.evaluate_suite(cases, ks=ks)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 2
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


def cmd_admit(args) -> int:
    """Per-unit rights admission (M9-B)."""
    import urllib.parse
    from .admission import units as U
    from .db import connect
    if args.sub == "survey":
        recs, sha, url = U.fetch_geoboundaries_index(args.level)
        dec = [U.classify_geoboundary(m) for m in recs]
        out = {"index_url": url, "index_sha256": sha, **U.survey(dec)}
        if args.record:
            conn = connect()
            n = U.record_admissions(conn, "geoboundaries", dec,
                                    index_url=url, index_sha256=sha)
            conn.commit()
            out["recorded"] = n
        if args.out:
            Path(args.out).write_text(json.dumps(
                {**out, "decisions": dec}, indent=1, sort_keys=True))
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0
    if args.sub == "acquire":
        import urllib.error
        import urllib.request
        m = U.UNIT_RE.match(args.unit)
        if not m:
            print(json.dumps({"error": f"unit must look like NZL-ADM1, got {args.unit!r}"}))
            return 1
        iso, level = m.groups()
        api = f"{U.GEOBOUNDARIES_API}/{iso}/{level}/"
        try:
            meta = json.loads(urllib.request.urlopen(urllib.request.Request(  # nosec B310  # noqa: S310 — URL is https constant + regex-validated path segments
                api, headers={"User-Agent": "meridian-admission/1.0"}), timeout=60).read())
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(json.dumps({"error": f"could not read the unit's metadata: {e}"}))
            return 1
        gj = meta["simplifiedGeometryGeoJSON" if args.simplified else "gjDownloadURL"]
        host = urllib.parse.urlparse(gj).hostname
        conn = connect()
        rec = U.current_admission(conn, "geoboundaries", args.unit)
        if (host != "www.geoboundaries.org"
                or not U.admission_url_matches(gj, (rec or {}).get("download_url") or "")):
            print(json.dumps({"error": f"unexpected download URL {gj!r}"}))
            return 1
        # the recorded decision was made on an earlier index: re-classify the
        # CURRENT record and refuse if it no longer says the same thing
        live = U.classify_geoboundary(meta)
        if rec and (live["decision"] != "admitted"
                    or live["boundary_id"] != rec["boundary_id"]
                    or live["licence_text"] != rec["licence_text"]
                    or not U.admission_url_matches(
                        live.get("download_url") or "", rec.get("download_url") or "")):
            print(json.dumps({"denied": True, "unit": args.unit,
                              "reason": "the publisher's current record differs from the recorded "
                                        "admission — re-run `admit survey --record`",
                              "live": {k: live[k] for k in ("decision", "licence_text", "boundary_id", "reason")}},
                             indent=2))
            return 2
        try:
            card = U.admitted_unit_card(conn, load_card(DATASETS_DIR, "geoboundaries"),
                                        args.unit, gj)
        except PermissionError as e:
            print(json.dumps({"denied": True, "unit": args.unit, "reason": str(e)}, indent=2))
            return 2
        try:
            result = acquire("geoboundaries", _store(args.root), card=card,
                             url_override=gj, max_bytes=args.max_bytes)
        except PolicyDenied as e:
            print(json.dumps({"denied": True, "reasons": e.reasons}, indent=2))
            return 2
        print(json.dumps(result["manifest"], indent=2, sort_keys=True))
        return 0
    rows = connect().execute(
        "SELECT DISTINCT ON (unit_key) unit_key, decision, licence_domain,"
        " licence_id, reason FROM unit_admissions WHERE dataset_id='geoboundaries'"
        " ORDER BY unit_key, decided_at DESC, admission_id DESC").fetchall()
    for r in rows:
        if args.decision and r[1] != args.decision:
            continue
        print(json.dumps(dict(zip(("unit", "decision", "domain", "licence", "reason"), r, strict=False))))
    return 0


def cmd_eligibility(args) -> int:
    if args.dataset_id:
        cards = [load_card(DATASETS_DIR, args.dataset_id)]
    else:
        cards = [load_card(DATASETS_DIR, p.stem)
                 for p in sorted(DATASETS_DIR.glob("*.json"))]
    out = []
    for c in cards:
        reasons = check_eligibility(c)
        out.append({"dataset_id": c["dataset_id"],
                    "eligible": not reasons, "reasons": reasons})
    print(json.dumps(out, indent=2))
    return 0


# ---------------- M2 canonical commands ----------------

def _pg():
    from . import db as meridian_db
    conn = meridian_db.connect()
    meridian_db.migrate(conn)
    conn.commit()
    return conn


def cmd_db_migrate(args) -> int:
    """Apply migrations with bounded connect retry.

    Fresh Postgres containers accept-then-refuse connections while
    initdb scripts run (the docker-entrypoint temp-server phase passes
    pg_isready before the real postmaster starts). Retry only the
    connect/migrate-availability window; deterministic migration
    errors (checksum mismatch, bad SQL) still fail immediately.
    """
    import os
    import time
    from . import db as meridian_db
    from .ops.deploy_secrets import check_pg_password_for_startup
    pg_err = check_pg_password_for_startup(
        os.environ.get("MERIDIAN_PG_PASSWORD"))
    if pg_err:
        print(pg_err, file=sys.stderr)
        return 1
    wait_s = float(os.environ.get("MERIDIAN_MIGRATE_WAIT_S", "60"))
    interval = 2.0
    deadline = time.monotonic() + wait_s
    attempt = 0
    while True:
        attempt += 1
        try:
            conn = meridian_db.connect()
            try:
                applied = meridian_db.migrate(conn)
                conn.commit()
            finally:
                conn.close()
            break
        except Exception as exc:
            # retry only connection-level failures; migration content
            # errors are deterministic and must surface immediately
            from psycopg import OperationalError
            retryable = isinstance(exc, OperationalError) or (
                "connection" in str(exc).lower()
                and "failed" in str(exc).lower())
            if not retryable or time.monotonic() >= deadline:
                print(f"db migrate failed after {attempt} attempt(s): "
                      f"{type(exc).__name__}: {exc}", file=sys.stderr)
                return 1
            print(f"db migrate: connect attempt {attempt} failed "
                  f"({type(exc).__name__}); retrying in "
                  f"{interval:.0f}s", file=sys.stderr)
            time.sleep(interval)
    print(json.dumps({"applied": applied}, indent=2))
    return 0


def cmd_db_status(args) -> int:
    from . import db as meridian_db
    conn = meridian_db.connect()
    status = meridian_db.migration_status(conn)
    health = conn.execute("SELECT postgis_version()").fetchone()
    conn.close()
    print(json.dumps({"migrations": status,
                      "postgis": health[0] if health else None}, indent=2))
    return 0


def cmd_extract(args) -> int:
    from .extract.runner import run_extraction
    conn = _pg()
    try:
        kwargs = {}
        if args.adapter == "csv":
            kwargs = {"lon_column": args.lon_column, "lat_column": args.lat_column,
                      "id_column": args.id_column}
        elif args.adapter == "shapefile" and args.id_column:
            kwargs = {"id_column": args.id_column}
        res = run_extraction(
            conn, Path(args.file).read_bytes(), dataset_id=args.dataset_id,
            adapter=args.adapter, licence_domain=args.licence_domain,
            release_id=args.release_id, asset_id=args.asset_id, **kwargs)
        conn.commit()
        print(json.dumps(res, indent=2))
        return 0
    finally:
        conn.close()


def cmd_propose(args) -> int:
    from .canonical.proposals import ProposalService
    spec = json.loads(Path(args.proposal_json).read_text())
    conn = _pg()
    try:
        ps = ProposalService(conn)
        res = ps.submit(
            spec["proposal_type"], spec.get("payload", {}),
            spec.get("licence_domains", []), agent_id=args.agent_id,
            idempotency_key=args.idempotency_key,
            subject_refs=spec.get("subject_refs"),
            confidence=spec.get("confidence"),
            agent_version=spec.get("agent_version"))
        conn.commit()
        print(json.dumps(res, indent=2))
        return 0
    finally:
        conn.close()


def cmd_decide(args) -> int:
    from .canonical.proposals import ProposalService
    conn = _pg()
    try:
        ps = ProposalService(conn)
        res = ps.decide(args.proposal_id)
        print(json.dumps(res, indent=2, default=str))
        return 0 if res["decision"] == "accept" else 1
    finally:
        conn.close()


# ---------------- M3 workflow commands ----------------

def _engine():
    from .pipeline import build_engine
    conn = _pg()
    return conn, build_engine(conn)


def cmd_wf_submit(args) -> int:
    conn, engine = _engine()
    try:
        spec = json.loads(Path(args.input_json).read_text()) if args.input_json else {}
        res = engine.submit(args.kind, spec, args.idempotency_key,
                            correlation_id=args.correlation_id)
        conn.commit()
        print(json.dumps(res, indent=2))
        return 0
    finally:
        conn.close()


def cmd_wf_list(args) -> int:
    conn, engine = _engine()
    try:
        print(json.dumps(engine.list_workflows(status=args.status,
                                               limit=args.limit),
                         indent=2))
        return 0
    finally:
        conn.close()


def cmd_wf_show(args) -> int:
    conn, engine = _engine()
    try:
        wf = engine.get_workflow(args.workflow_id)
        if not wf:
            print(json.dumps({"error": "not found"}))
            return 1
        print(json.dumps(wf, indent=2, default=str))
        return 0
    finally:
        conn.close()


def cmd_wf_attempts(args) -> int:
    conn, engine = _engine()
    try:
        wf = engine.get_workflow(args.workflow_id)
        if not wf:
            print(json.dumps({"error": "not found"}))
            return 1
        out = {}
        for s in wf["stages"]:
            out[s["stage"]] = engine.stage_attempts(s["stage_id"])
        print(json.dumps(out, indent=2, default=str))
        return 0
    finally:
        conn.close()


def cmd_status(args) -> int:
    from . import ops
    conn = _pg()
    try:
        print(json.dumps(ops.summarize(conn), indent=2, default=str))
        return 0
    finally:
        conn.close()


def cmd_wf_explain(args) -> int:
    from . import ops
    conn = _pg()
    try:
        res = ops.explain_workflow(conn, args.workflow_id)
        if res is None:
            print(json.dumps({"error": "not found"}))
            return 1
        print(json.dumps(res, indent=2, default=str))
        return 0
    finally:
        conn.close()


def cmd_wf_cancel(args) -> int:
    conn, engine = _engine()
    try:
        print(json.dumps(engine.cancel(args.workflow_id, args.reason),
                         indent=2))
        return 0
    finally:
        conn.close()


def cmd_wf_retry(args) -> int:
    conn, engine = _engine()
    try:
        print(json.dumps(engine.retry_stage(args.stage_id), indent=2))
        return 0
    finally:
        conn.close()


def cmd_wf_run(args) -> int:
    from .workflow.worker import Worker
    conn, engine = _engine()
    try:
        w = Worker(engine, worker_id=args.worker_id,
                   lease_ttl=args.lease_ttl)
        if args.daemon:
            n = w.run_daemon(poll_interval=args.poll, max_stages=args.max_stages)
        else:
            n = w.run_loop(max_stages=args.max_stages)
        print(json.dumps({"stages_executed": n}, indent=2))
        return 0
    finally:
        conn.close()


def cmd_apikey(args) -> int:
    from .gateway import auth as gauth
    conn = _pg()
    try:
        if args.sub == "create":
            res = gauth.create_key(
                conn, actor=args.created_by or "operator",
                label=args.label, scopes=args.scopes,
                environment=args.environment,
                rate_limit_rpm=args.rate_limit_rpm,
                expires_at=None,
                allowed_origins=args.allowed_origins,
                daily_quota=args.daily_quota)
            print(json.dumps(res, indent=2))
            print("# store the api_key value now — it is shown once",
                  file=sys.stderr)
        elif args.sub == "list":
            print(json.dumps({"keys": gauth.list_keys(conn)}, indent=2))
        elif args.sub == "revoke":
            print(json.dumps(gauth.revoke_key(conn, args.key_id,
                                              "operator"), indent=2))
        return 0
    finally:
        conn.close()


def cmd_usage(args) -> int:
    from .gateway import ratelimit
    if args.sub == "reserve-trial-summarize":
        from .gateway.reserve_analysis import summarize_trial
        trial = json.loads(Path(args.trial_json).read_text(encoding="utf-8"))
        print(json.dumps(summarize_trial(trial), indent=2, sort_keys=True))
        return 0
    if args.sub == "reserve-abuse-model":
        from .gateway.reserve_analysis import abuse_burst_model
        print(json.dumps(abuse_burst_model(
            limit=int(args.limit),
            reserve=int(args.reserve),
            attacker_workers=int(args.attacker_workers),
            honest_workers=int(args.honest_workers),
            requests_per_worker=int(args.requests_per_worker),
        ), indent=2, sort_keys=True))
        return 0
    if args.sub == "fairness":
        if getattr(args, "summary_json", None):
            doc = json.loads(Path(args.summary_json).read_text(encoding="utf-8"))
        else:
            conn = _pg()
            try:
                doc = ratelimit.usage_summary(conn, since_hours=args.hours)
            finally:
                conn.close()
        print(json.dumps(
            ratelimit.fairness_from_usage(
                doc, dominant_share=args.dominant_share),
            indent=2, sort_keys=True))
        return 0
    conn = _pg()
    try:
        if args.sub == "summary":
            print(json.dumps(ratelimit.usage_summary(
                conn, since_hours=args.hours), indent=2))
        elif args.sub == "prune":
            print(json.dumps(ratelimit.prune_usage(
                conn, days=args.days, batch=args.batch,
                dry_run=args.dry_run), indent=2))
        return 0
    finally:
        conn.close()


def cmd_freshness(args) -> int:
    from . import freshness
    conn = _pg()
    try:
        if args.sub == "check":
            res = freshness.check_all(
                conn, timeout=args.timeout,
                only=args.dataset or None)
            print(json.dumps(res, indent=2, default=str))
        elif args.sub == "snapshots":
            res = freshness.check_snapshots(
                conn, args.root, timeout=args.timeout,
                only_dataset=args.dataset)
            print(json.dumps(res, indent=2, default=str))
        elif args.sub == "plan":
            print(json.dumps(freshness.rebuild_plan(conn), indent=2,
                             default=str))
        else:
            print(json.dumps(freshness.report(conn), indent=2,
                             default=str))
        return 0
    finally:
        conn.close()


def cmd_ingest(args) -> int:
    """Bulk, resumable GeoNames staging (GEO-0011 M9-C). Reads archived,
    hash-verified snapshots by sha256; never writes canonical entities."""
    from .ingest import geonames_bulk as gb
    from .acquire.engine import load_card
    from .archive.store import ArchiveStore
    from .canonical.service import CanonicalService
    conn = _pg()
    try:
        if args.sub == "status":
            print(json.dumps(gb.list_jobs(conn, args.dataset_id),
                             indent=2, default=str))
            return 0
        if args.sub == "reconcile":
            res = gb.reconcile(conn, dataset_id=args.dataset_id,
                               feature_snapshot=args.features_sha,
                               alt_snapshot=args.alt_sha)
            print(json.dumps(res, indent=2))
            return 0 if res["ok"] else 1
        card = load_card("source-manifests/datasets", args.dataset_id)
        CanonicalService(conn, actor="ingest/cli").upsert_dataset(
            args.dataset_id, card.get("provider_id", "unknown"), card)
        conn.commit()
        store = ArchiveStore(args.root)
        domain = card["licence_domain"]

        def prog(key, lines, secs):
            if lines % (args.batch_size * 10) == 0:
                print(f"[{secs:8.1f}s] {key.split('|')[0]} "
                      f"lines={lines:,} ({lines / max(secs, 1e-9):,.0f}/s)",
                      file=sys.stderr)
        out = {}
        if args.features_sha:
            path = store.blob_path(args.features_sha)
            out["features"] = gb.stage_features(
                conn, path, dataset_id=args.dataset_id,
                snapshot_sha256=args.features_sha, licence_domain=domain,
                country_filter=args.country or None,
                feature_classes=args.feature_class or None,
                min_population=args.min_population,
                batch_size=args.batch_size, max_batches=args.max_batches,
                progress=prog)
        if args.alt_sha:
            path = store.blob_path(args.alt_sha)
            out["alt_names"] = gb.stage_alt_names(
                conn, path, dataset_id=args.dataset_id,
                snapshot_sha256=args.alt_sha, licence_domain=domain,
                batch_size=args.batch_size, max_batches=args.max_batches,
                progress=prog)
        print(json.dumps(out, indent=2, default=str))
        return 0
    finally:
        conn.close()


def cmd_coverage(args) -> int:
    """Persistent measured coverage index (GEO-0011 M9-D)."""
    from . import coverage
    if args.sub == "intel-summarize":
        from .coverage_intel import (
            answer_coverage_questions,
            routing_directionality_gap,
            summarize_layer_rows,
        )
        doc = json.loads(Path(args.rows_json).read_text(encoding="utf-8"))
        rows = doc if isinstance(doc, list) else doc.get("rows") or []
        out = summarize_layer_rows(rows)
        ddoc = None
        if getattr(args, "directionality_json", None):
            ddoc = json.loads(
                Path(args.directionality_json).read_text(encoding="utf-8"))
            out["directionality_gap"] = routing_directionality_gap(ddoc)
        out["answers"] = answer_coverage_questions(out, directionality=ddoc)
        print(json.dumps(out, indent=2, sort_keys=True, default=str))
        return 0
    if args.sub == "change-diff":
        from .coverage_change import diff_layer_snapshots
        before = json.loads(Path(args.before_json).read_text(encoding="utf-8"))
        after = json.loads(Path(args.after_json).read_text(encoding="utf-8"))
        brows = before if isinstance(before, list) else before.get("rows") or []
        arows = after if isinstance(after, list) else after.get("rows") or []
        print(json.dumps(
            diff_layer_snapshots(brows, arows),
            indent=2, sort_keys=True, default=str))
        return 0
    if args.sub == "subscription-match":
        from .spatial_subscriptions import match_change_diff
        diff = json.loads(Path(args.change_json).read_text(encoding="utf-8"))
        subs_doc = json.loads(
            Path(args.subscriptions_json).read_text(encoding="utf-8"))
        subs = (subs_doc if isinstance(subs_doc, list)
                else subs_doc.get("subscriptions") or [])
        event_bbox = None
        if args.event_bbox:
            parts = [float(x) for x in args.event_bbox.split(",")]
            event_bbox = parts
        print(json.dumps(
            match_change_diff(subs, diff, event_bbox=event_bbox),
            indent=2, sort_keys=True, default=str))
        return 0
    if args.sub == "structure-gap-match":
        from .coverage_intel import package_structure_gap
        from .spatial_subscriptions import match_structure_gap
        raw = json.loads(Path(args.structure_json).read_text(encoding="utf-8"))
        # Accept either verify_structure output or a package_structure_gap dict.
        gap = raw if isinstance(raw, dict) and "known" in raw else (
            package_structure_gap(raw))
        subs_doc = json.loads(
            Path(args.subscriptions_json).read_text(encoding="utf-8"))
        subs = (subs_doc if isinstance(subs_doc, list)
                else subs_doc.get("subscriptions") or [])
        event_bbox = None
        if args.event_bbox:
            event_bbox = [float(x) for x in args.event_bbox.split(",")]
        print(json.dumps(
            match_structure_gap(
                subs, gap, event_bbox=event_bbox,
                layer=getattr(args, "layer", None) or "roads"),
            indent=2, sort_keys=True, default=str))
        return 0
    if args.sub == "soft-mode-rights":
        from .routing.soft_mode_sources import rights_review_checklist
        print(json.dumps(
            rights_review_checklist(args.source_id),
            indent=2, sort_keys=True))
        return 0
    conn = _pg()
    try:
        if args.sub == "build-staged":
            res = coverage.build_staged(
                conn, dataset_id=args.dataset_id,
                snapshot_sha256=args.snapshot_sha256,
                feature_classes=args.feature_class or None,
                base_zoom=args.base_zoom)
        elif args.sub == "append-points":
            pts = coverage.parse_points_file(
                Path(args.points_file).read_text(encoding="utf-8"))
            res = coverage.append_points(
                conn, layer=args.layer, dataset_id=args.dataset_id,
                snapshot_sha256=args.snapshot_sha256, points=pts,
                base_zoom=args.base_zoom)
        elif args.sub == "build-search":
            res = coverage.build_search_layers(conn,
                                               base_zoom=args.base_zoom)
        elif args.sub == "attribution":
            res = coverage.attribution(conn, zoom=args.zoom,
                                       limit=args.limit)
        else:
            res = coverage.status(conn)
        print(json.dumps(res, indent=2, default=str))
        return 0
    finally:
        conn.close()


def cmd_search(args) -> int:
    from .search.index import SearchIndexError
    from .search.service import SearchService
    conn = _pg()
    try:
        svc = SearchService(conn, actor="operator/cli")
        try:
            res = svc.retire_generation(args.generation_id,
                                        force=args.force)
        except SearchIndexError as exc:
            print(json.dumps({"error": str(exc)}))
            return 1
        print(json.dumps(res, indent=2, default=str))
        return 0
    finally:
        conn.close()


def cmd_region(args) -> int:
    from .region import package as rp
    from .region import registry as rg
    if args.sub == "verify":
        res = rp.verify_package(args.package, deep=args.deep)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1
    conn = _pg()
    try:
        try:
            if args.sub == "define":
                res = rg.define_region(
                    conn, args.region_id, args.name,
                    [float(v) for v in args.bbox.split(",")],
                    args.country or [], args.description)
            elif args.sub == "release":
                res = rg.build_release(
                    conn, args.region_id,
                    include=(["vector"] if args.vector_only else
                             ["raster"] if args.raster_only else
                             ["vector", "raster"]))
            elif args.sub == "activate":
                res = rg.activate_release(conn, args.release_id,
                                          reason=args.reason or "")
            elif args.sub == "list":
                res = {"regions": rg.list_regions(conn)}
            elif args.sub == "releases":
                res = {"releases": rg.list_releases(conn, args.region_id)}
            else:                                   # build (v1/v2 file)
                if args.raster_only and args.vector_only:
                    raise SystemExit(
                        "--raster-only and --vector-only are exclusive")
                include = (["raster"] if args.raster_only else
                           ["vector"] if args.vector_only else
                           ["vector", "raster"])
                manifest = rp.build_region(
                    conn, region_id=args.region_id, name=args.name,
                    bounds=[float(v) for v in args.bbox.split(",")],
                    out_path=args.out, include=include,
                    subset=args.subset)
                res = {"out": args.out,
                       "contents": len(manifest["contents"]),
                       "manifest": manifest}
        except (rg.RegionError, ValueError) as exc:
            print(json.dumps({"error": str(exc)}))
            return 1
        print(json.dumps(res, indent=2, default=str))
        return 0
    finally:
        conn.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="meridian", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("profile", help="profile files by content")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_profile)

    p = sub.add_parser("archive", help="archive operations")
    asub = p.add_subparsers(dest="sub", required=True)
    pv = asub.add_parser("verify")
    pv.add_argument("--root", default=str(DEFAULT_ROOT))
    pv.set_defaults(fn=cmd_archive_verify)
    pl = asub.add_parser("list", help="list on-disk CAS blobs (no re-hash)")
    pl.add_argument("--root", default=str(DEFAULT_ROOT))
    pl.set_defaults(fn=cmd_archive_list)
    pi = asub.add_parser(
        "inventory",
        help="fast ledger↔disk inventory (no content re-hash)")
    pi.add_argument("--root", default=str(DEFAULT_ROOT))
    pi.set_defaults(fn=cmd_archive_inventory)
    ps = asub.add_parser("stat", help="stat one CAS blob (no re-hash)")
    ps.add_argument("sha256")
    ps.add_argument("--root", default=str(DEFAULT_ROOT))
    ps.set_defaults(fn=cmd_archive_stat)
    ph = asub.add_parser("has", help="existence check for one CAS blob")
    ph.add_argument("sha256")
    ph.add_argument("--root", default=str(DEFAULT_ROOT))
    ph.set_defaults(fn=cmd_archive_has)
    ppt = asub.add_parser(
        "purge-tmp", help="remove .tmp- crash leftovers under blobs/")
    ppt.add_argument("--root", default=str(DEFAULT_ROOT))
    ppt.add_argument("--dry-run", action="store_true")
    ppt.set_defaults(fn=cmd_archive_purge_tmp)
    pis = asub.add_parser(
        "incoming-staleness",
        help="age report for .incoming- / .tmp- leftovers (never deletes)")
    pis.add_argument("--root", default=str(DEFAULT_ROOT))
    pis.add_argument(
        "--grace-s", type=float, default=3600.0,
        help="age above which leftovers are marked stale (default 3600)")
    pis.set_defaults(fn=cmd_archive_incoming_staleness)
    pgc = asub.add_parser(
        "gc",
        help="GC unreferenced CAS blobs (dry-run by default; never deletes ledger refs)")
    pgc.add_argument("--root", default=str(DEFAULT_ROOT))
    pgc.add_argument(
        "--execute", action="store_true",
        help="actually delete candidates (default is dry-run)")
    pgc.add_argument(
        "--protect", action="append", default=[],
        help="sha256 to keep even if unreferenced (repeatable)")
    pgc.add_argument(
        "--protect-json", default=None,
        help="JSON file of locator records (package/mrgbin) to protect")
    pgc.add_argument(
        "--protect-active-routing", action="store_true",
        help="protect digests from ACTIVE routing_graph_generations.stats")
    pgc.add_argument(
        "--protect-catalogue", default=None,
        help="JSON routing artefact catalogue whose digests to protect")
    pgc.add_argument(
        "--min-age-s", type=float, default=3600.0,
        help="grace period; skip blobs newer than this many seconds")
    pgc.add_argument(
        "--text-report", action="store_true",
        help="also print a human-readable GC deletion/dry-run report")
    pgc.set_defaults(fn=cmd_archive_gc)
    pgd = asub.add_parser(
        "gc-protect-dump",
        help="dump ACTIVE routing package/mrgbin digests for archive gc")
    pgd.add_argument("--out", default=None, help="optional output JSON path")
    pgd.set_defaults(fn=cmd_archive_gc_protect_dump)
    prp = asub.add_parser(
        "retention-plan",
        help="dry-run CAS retention / GC plan (never deletes)")
    prp.add_argument("--retention-days", type=float, default=None)
    prp.add_argument("--grace-s", type=float, default=None)
    prp.add_argument("--protect-json", default=None)
    prp.add_argument("--protect-catalogue", default=None)
    prp.add_argument(
        "--no-protect-active-routing", action="store_true",
        help="omit active-routing protect flag in the plan")
    prp.add_argument("--text-report", action="store_true")
    prp.set_defaults(fn=cmd_archive_retention_plan)
    pvb = asub.add_parser(
        "verify-blobs", help="batch re-hash CAS blobs (max 256)")
    pvb.add_argument("sha256", nargs="+")
    pvb.add_argument("--root", default=str(DEFAULT_ROOT))
    pvb.set_defaults(fn=cmd_archive_verify_blobs)
    pcv = asub.add_parser(
        "catalogue-verify",
        help="verify routing artefact catalogue digests against CAS store")
    pcv.add_argument("catalogue", help="path to catalogue JSON")
    pcv.add_argument("--root", default=str(DEFAULT_ROOT))
    pcv.add_argument(
        "--orphans", action="store_true",
        help="list store digests not referenced by the catalogue (no delete)")
    pcv.add_argument(
        "--rehash", action="store_true",
        help="also re-hash a capped sample of present catalogue digests")
    pcv.add_argument(
        "--sample-limit", type=int, default=32,
        help="max digests to re-hash with --rehash (cap 256)")
    pcv.add_argument(
        "--include-retired", action="store_true",
        help="include retired catalogue entries in --rehash sample")
    pcv.set_defaults(fn=cmd_archive_catalogue_verify)
    pps = asub.add_parser(
        "partition-set-ready",
        help="ADR-0018 partition_set stitch readiness (CAS presence only)")
    pps.add_argument("--catalogue", required=True,
                     help="routing artefact catalogue JSON path")
    pps.add_argument("--root", default=str(DEFAULT_ROOT))
    pps.add_argument(
        "--sha256", default=None,
        help="optional partition_set digest (default: newest active)")
    pps.set_defaults(fn=cmd_archive_partition_set_ready)
    psv = asub.add_parser(
        "stream-verify",
        help="chunked SHA-256 verify of a filesystem path (large artifacts)")
    psv.add_argument("path")
    psv.add_argument("expected_sha256")
    psv.add_argument("--chunk", type=int, default=1024 * 1024)
    psv.add_argument(
        "--prefix-length", type=int, default=None,
        help="verify only the first N bytes (truncated/multipart resume)")
    psv.set_defaults(fn=cmd_archive_stream_verify)
    pmr = asub.add_parser(
        "multipart-resume",
        help="assess truncated multipart download for resume (never fetches)")
    pmr.add_argument("path")
    pmr.add_argument("--expected-size", type=int, required=True)
    pmr.add_argument("--expected-sha256", default=None,
                     help="full digest when local size already matches")
    pmr.add_argument("--prefix-sha256", default=None,
                     help="digest of the first prefix-length bytes")
    pmr.add_argument("--prefix-length", type=int, default=None)
    pmr.add_argument("--chunk", type=int, default=1024 * 1024)
    pmr.set_defaults(fn=cmd_archive_multipart_resume)
    prr = asub.add_parser(
        "read-range", help="partial CAS blob read (local Range analogue)")
    prr.add_argument("sha256")
    prr.add_argument("--offset", type=int, default=0)
    prr.add_argument("--length", type=int, default=None)
    prr.add_argument("--out", default=None, help="write bytes to file")
    prr.add_argument(
        "--base64", action="store_true",
        help="emit JSON with data_base64 instead of raw stdout bytes")
    prr.add_argument("--root", default=str(DEFAULT_ROOT))
    prr.set_defaults(fn=cmd_archive_read_range)
    pia = asub.add_parser(
        "integrity-audit",
        help="inventory + capped digest sample (never deletes)")
    pia.add_argument("--sample-limit", type=int, default=32)
    pia.add_argument("--root", default=str(DEFAULT_ROOT))
    pia.set_defaults(fn=cmd_archive_integrity_audit)
    pp = asub.add_parser("put")
    pp.add_argument("file")
    pp.add_argument("--root", default=str(DEFAULT_ROOT))
    pp.set_defaults(fn=cmd_archive_put)

    p = sub.add_parser("acquire", help="acquire a registry dataset")
    p.add_argument("dataset_id")
    p.add_argument("--root", default=str(DEFAULT_ROOT))
    p.add_argument("--allow-http", action="store_true")
    p.add_argument("--max-bytes", type=int, default=2 * 1024 ** 3)
    p.add_argument("--timeout", type=float, default=60.0)
    p.add_argument("--opener", choices=["urllib", "file"], default="urllib",
                   help="'file' enables file:// URLs via --url or card entries (offline dev)")
    p.add_argument("--url", default=None,
                   help="override download URL (required for file:// unless card lists one)")
    p.set_defaults(fn=cmd_acquire)

    p = sub.add_parser(
        "acquire-ogc",
        help="acquire a paginated OGC API Features collection into the archive",
    )
    p.add_argument("dataset_id")
    p.add_argument("collection_id")
    p.add_argument("--root", default=str(DEFAULT_ROOT))
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--timeout", type=float, default=60.0)
    p.add_argument("--allow-http", action="store_true")
    p.set_defaults(fn=cmd_acquire_ogc)

    p = sub.add_parser(
        "acquire-schedule",
        help="bounded acquire ticket scheduler (plan only; no network)",
    )
    ass = p.add_subparsers(dest="sub", required=True)
    def _add_schedule_common(sp):
        sp.add_argument("--tickets-json", required=True,
                        help="JSON list / {tickets:[...]} / JSONL of tickets")
        sp.add_argument("--leases", required=True, help="lease directory")
        sp.add_argument("--idempo", default=None, help="idempotency JSON path")
        sp.add_argument("--rate-table", default=None,
                        help="optional rate table JSON")
        sp.add_argument("--owner", default="scheduler")
        sp.add_argument("--max-inflight", type=int, default=2)
        sp.add_argument("--lease-ttl", type=float, default=300.0)
        sp.set_defaults(fn=cmd_acquire_schedule)

    asp = ass.add_parser("plan", help="classify runnable vs idempo-skipped tickets")
    _add_schedule_common(asp)
    awp = ass.add_parser(
        "worker-plan",
        help="persistent worker loop plan over a ticket file (no network)")
    _add_schedule_common(awp)
    awe = ass.add_parser(
        "worker-echo",
        help="dev: run ticket file through scheduler with echo worker (no network)")
    _add_schedule_common(awe)

    p = sub.add_parser("eligibility", help="show acquisition eligibility")
    p.add_argument("--dataset-id", default=None)
    p.set_defaults(fn=cmd_eligibility)

    # ---- M2 canonical commands ----
    p = sub.add_parser("db", help="canonical database operations")
    dsub = p.add_subparsers(dest="sub", required=True)
    pm = dsub.add_parser("migrate", help="apply pending migrations")
    pm.set_defaults(fn=cmd_db_migrate)
    ps = dsub.add_parser("status", help="migration status + health")
    ps.set_defaults(fn=cmd_db_status)

    p = sub.add_parser("extract", help="run a staging extraction")
    p.add_argument("file")
    p.add_argument("--dataset-id", required=True)
    p.add_argument("--adapter", default="geojson",
                   choices=["geojson", "csv", "gpkg", "geoparquet",
                            "shapefile"])
    p.add_argument("--licence-domain", required=True)
    p.add_argument("--release-id", default=None)
    p.add_argument("--asset-id", default=None)
    p.add_argument("--lon-column", default="lon")
    p.add_argument("--lat-column", default="lat")
    p.add_argument("--id-column", default=None)
    p.set_defaults(fn=cmd_extract)

    p = sub.add_parser("propose", help="submit a canonical proposal (JSON file)")
    p.add_argument("proposal_json")
    p.add_argument("--idempotency-key", required=True)
    p.add_argument("--agent-id", default="cli/1.0")
    p.set_defaults(fn=cmd_propose)

    p = sub.add_parser("decide", help="run policy decision on a proposal")
    p.add_argument("proposal_id")
    p.set_defaults(fn=cmd_decide)

    p = sub.add_parser("status",
                       help="platform health + pipeline summary (M3)")
    p.set_defaults(fn=cmd_status)

    # ---- M3 workflow commands ----
    p = sub.add_parser("workflow", help="durable workflow operations")
    wsub = p.add_subparsers(dest="sub", required=True)
    pw = wsub.add_parser("submit", help="submit a workflow")
    pw.add_argument("kind")
    pw.add_argument("--input-json", default=None,
                    help="path to JSON input file (default {})")
    pw.add_argument("--idempotency-key", required=True)
    pw.add_argument("--correlation-id", default=None)
    pw.set_defaults(fn=cmd_wf_submit)
    pl = wsub.add_parser("list", help="list workflows")
    pl.add_argument("--status", default=None)
    pl.add_argument("--limit", type=int, default=50)
    pl.set_defaults(fn=cmd_wf_list)
    ph = wsub.add_parser("show", help="inspect a workflow + stages")
    ph.add_argument("workflow_id")
    ph.set_defaults(fn=cmd_wf_show)
    pa = wsub.add_parser("attempts", help="show stage attempt history")
    pa.add_argument("workflow_id")
    pa.set_defaults(fn=cmd_wf_attempts)
    pe = wsub.add_parser("explain", help="diagnose a workflow's state")
    pe.add_argument("workflow_id")
    pe.set_defaults(fn=cmd_wf_explain)
    pr = wsub.add_parser("retry", help="retry a dead/failed stage")
    pr.add_argument("stage_id")
    pr.set_defaults(fn=cmd_wf_retry)
    pc = wsub.add_parser("cancel", help="cancel an unfinished workflow")
    pc.add_argument("workflow_id")
    pc.add_argument("--reason", required=True)
    pc.set_defaults(fn=cmd_wf_cancel)
    prun = wsub.add_parser("run", help="run a worker (drain or daemon)")
    prun.add_argument("--worker-id", default=None)
    prun.add_argument("--lease-ttl", type=float, default=60.0)
    prun.add_argument("--daemon", action="store_true")
    prun.add_argument("--poll", type=float, default=1.0)
    prun.add_argument("--max-stages", type=int, default=None)
    prun.set_defaults(fn=cmd_wf_run)

    # ---- M8 public API access ----
    p = sub.add_parser("apikey", help="API key management (operator)")
    asub = p.add_subparsers(dest="sub", required=True)
    pc = asub.add_parser("create", help="issue a new API key")
    pc.add_argument("--label", default=None)
    pc.add_argument("--scopes", nargs="*", default=None,
                    help="subset of: " + ",".join(
                        __import__("meridian.gateway.auth",
                                   fromlist=["SCOPES"]).SCOPES))
    pc.add_argument("--environment", default="dev",
                    choices=["dev", "staging", "live"])
    pc.add_argument("--rate-limit-rpm", type=int, default=600)
    pc.add_argument("--created-by", default=None)
    pc.add_argument("--allowed-origins", nargs="*", default=None,
                    help="publishable key: exact http(s) origins")
    pc.add_argument("--daily-quota", type=int, default=None)
    pc.set_defaults(fn=cmd_apikey)
    pl2 = asub.add_parser("list", help="list API keys (hashes only)")
    pl2.set_defaults(fn=cmd_apikey)
    pr2 = asub.add_parser("revoke", help="revoke an API key")
    pr2.add_argument("key_id")
    pr2.set_defaults(fn=cmd_apikey)

    p = sub.add_parser("usage", help="API usage accounting (operator)")
    usub = p.add_subparsers(dest="sub", required=True)
    pu = usub.add_parser("summary", help="usage rollup")
    pu.add_argument("--hours", type=int, default=24)
    pu.set_defaults(fn=cmd_usage)
    pp2 = usub.add_parser("prune",
                          help="delete old usage events + rate counters")
    pp2.add_argument("--days", type=int, default=None,
                     help="usage retention days "
                          "(default MERIDIAN_USAGE_RETENTION_DAYS=30)")
    pp2.add_argument("--batch", type=int, default=5000)
    pp2.add_argument("--dry-run", action="store_true")
    pp2.set_defaults(fn=cmd_usage)
    pf = usub.add_parser(
        "fairness",
        help="fairness/abuse heuristics over usage summary (offline JSON ok)")
    pf.add_argument("--hours", type=int, default=24)
    pf.add_argument("--summary-json", default=None,
                    help="optional usage_summary JSON (skips DB)")
    pf.add_argument("--dominant-share", type=float, default=0.8)
    pf.set_defaults(fn=cmd_usage)
    prt = usub.add_parser(
        "reserve-trial-summarize",
        help="compare scratch reserve trial JSON to analytical model (no DB)")
    prt.add_argument("--trial-json", required=True,
                     help="JSON from ratelimit_reserve_workers / similar")
    prt.set_defaults(fn=cmd_usage)
    pra = usub.add_parser(
        "reserve-abuse-model",
        help="analytical attacker burst under reserve>1 (no DB; default stays 1)")
    pra.add_argument("--limit", type=int, default=100)
    pra.add_argument("--reserve", type=int, default=8)
    pra.add_argument("--attacker-workers", type=int, default=4)
    pra.add_argument("--honest-workers", type=int, default=4)
    pra.add_argument("--requests-per-worker", type=int, default=100)
    pra.set_defaults(fn=cmd_usage)

    p = sub.add_parser("freshness",
                       help="source freshness checks (GEO-0011 M9)")
    fsub = p.add_subparsers(dest="sub", required=True)
    fc = fsub.add_parser("check", help="probe upstream sources")
    fc.add_argument("--dataset", action="append", default=None,
                    help="dataset_id to check (repeatable; "
                         "default: all)")
    fc.add_argument("--timeout", type=float, default=15.0)
    fc.set_defaults(fn=cmd_freshness)
    fr = fsub.add_parser("report", help="freshness report")
    fr.set_defaults(fn=cmd_freshness)
    fsn = fsub.add_parser("snapshots", help="compare each ARCHIVED "
                          "snapshot's source URL with the bytes we hold")
    fsn.add_argument("--root", default="data/archive")
    fsn.add_argument("--dataset", default=None)
    fsn.add_argument("--timeout", type=float, default=15.0)
    fsn.set_defaults(fn=cmd_freshness)
    fpl = fsub.add_parser("plan", help="refresh plan for changed snapshots")
    fpl.set_defaults(fn=cmd_freshness)

    p = sub.add_parser("ingest", help="bulk resumable GeoNames staging "
                       "(GEO-0011 M9-C)")
    isub = p.add_subparsers(dest="sub", required=True)
    ig = isub.add_parser("geonames", help="stage features and/or alt names")
    ig.add_argument("--dataset-id", default="geonames")
    ig.add_argument("--root", default="data/archive")
    ig.add_argument("--features-sha", help="sha256 of archived "
                    "allCountries/per-country zip")
    ig.add_argument("--alt-sha", help="sha256 of archived "
                    "alternateNamesV2 zip")
    ig.add_argument("--country", action="append")
    ig.add_argument("--feature-class", action="append")
    ig.add_argument("--min-population", type=int, default=None)
    ig.add_argument("--batch-size", type=int, default=20000)
    ig.add_argument("--max-batches", type=int, default=None,
                    help="stop after N batches (resume later)")
    ig.set_defaults(fn=cmd_ingest)
    ist = isub.add_parser("status", help="show ingest checkpoints")
    ist.add_argument("--dataset-id", default=None)
    ist.set_defaults(fn=cmd_ingest)
    irc = isub.add_parser("reconcile", help="verify staged data against "
                          "checkpoints; exit 1 on any broken invariant")
    irc.add_argument("--dataset-id", default="geonames")
    irc.add_argument("--features-sha", required=True)
    irc.add_argument("--alt-sha")
    irc.set_defaults(fn=cmd_ingest)

    p = sub.add_parser("coverage", help="persistent measured coverage "
                       "index (GEO-0011 M9-D)")
    csub = p.add_subparsers(dest="sub", required=True)
    cb = csub.add_parser("build-staged", help="index bulk-staged points")
    cb.add_argument("--dataset-id", default="geonames")
    cb.add_argument("--snapshot-sha256", required=True)
    cb.add_argument("--feature-class", action="append",
                    help="restrict to feature classes (repeatable)")
    cb.add_argument("--base-zoom", type=int, default=8)
    cb.set_defaults(fn=cmd_coverage)
    cap = csub.add_parser(
        "append-points",
        help="incrementally upsert lon/lat points into an existing snapshot")
    cap.add_argument("--layer", default="staged")
    cap.add_argument("--dataset-id", default="geonames")
    cap.add_argument("--snapshot-sha256", required=True)
    cap.add_argument("--points-file", required=True,
                     help="NDJSON {lon,lat,cc} or CSV lon,lat[,cc] lines")
    cap.add_argument("--base-zoom", type=int, default=8)
    cap.set_defaults(fn=cmd_coverage)
    cs = csub.add_parser("build-search",
                         help="index every ACTIVE search generation")
    cs.add_argument("--base-zoom", type=int, default=8)
    cs.set_defaults(fn=cmd_coverage)
    ca = csub.add_parser("attribution", help="per-country gap attribution")
    ca.add_argument("--zoom", type=int, default=6)
    ca.add_argument("--limit", type=int, default=50)
    ca.set_defaults(fn=cmd_coverage)
    cst = csub.add_parser("status", help="latest coverage builds")
    cst.set_defaults(fn=cmd_coverage)
    ci = csub.add_parser(
        "intel-summarize",
        help="read-only coverage intelligence from a rows JSON file (no DB)")
    ci.add_argument("--rows-json", required=True,
                    help="JSON list or {rows:[...]} of layer inventory rows")
    ci.add_argument("--directionality-json", default=None,
                    help="optional directionality completeness summary")
    ci.set_defaults(fn=cmd_coverage)
    ccd = csub.add_parser(
        "change-diff",
        help="diff two coverage inventory JSON snapshots (no DB)")
    ccd.add_argument("--before-json", required=True)
    ccd.add_argument("--after-json", required=True)
    ccd.set_defaults(fn=cmd_coverage)
    csm = csub.add_parser(
        "subscription-match",
        help="match change-diff keys to spatial interest subscriptions (no bus)")
    csm.add_argument("--change-json", required=True,
                     help="JSON from coverage change-diff")
    csm.add_argument("--subscriptions-json", required=True,
                     help="JSON list or {subscriptions:[...]} of interest records")
    csm.add_argument(
        "--event-bbox", default=None,
        help="optional west,south,east,north filter (comma-separated)")
    csm.set_defaults(fn=cmd_coverage)
    csg = csub.add_parser(
        "structure-gap-match",
        help="match package structure QC gaps to spatial subscriptions (no bus)")
    csg.add_argument("--structure-json", required=True,
                     help="JSON from package.verify_structure or package_structure_gap")
    csg.add_argument("--subscriptions-json", required=True,
                     help="JSON list or {subscriptions:[...]} of interest records")
    csg.add_argument(
        "--event-bbox", default=None,
        help="optional west,south,east,north filter (comma-separated)")
    csg.add_argument("--layer", default="roads",
                     help="layer key for synthetic structure_qc change (default roads)")
    csg.set_defaults(fn=cmd_coverage)
    csr = csub.add_parser(
        "soft-mode-rights",
        help="fail-closed soft-mode rights review checklist (no admission)")
    csr.add_argument("--source-id", required=True,
                     help="candidate id from soft_mode_sources catalogue")
    csr.set_defaults(fn=cmd_coverage)

    p = sub.add_parser("search", help="search index operations")
    ssub = p.add_subparsers(dest="sub", required=True)
    sr = ssub.add_parser("retire", help="retire an ACTIVE search generation")
    sr.add_argument("generation_id")
    sr.add_argument("--force", action="store_true",
                    help="allow retiring the only active generation")
    sr.set_defaults(fn=cmd_search)

    p = sub.add_parser("admit", help="per-unit rights admission (GEO-0011 M9-B)")
    asub = p.add_subparsers(dest="sub", required=True)
    a1 = asub.add_parser("survey", help="classify every geoBoundaries unit from its own licence")
    a1.add_argument("--level", default="ADM1")
    a1.add_argument("--record", action="store_true", help="persist decisions")
    a1.add_argument("--out", help="write the full decision list as JSON")
    a2 = asub.add_parser("acquire", help="acquire ONE admitted unit (e.g. NZL-ADM1)")
    a2.add_argument("--unit", required=True)
    a2.add_argument("--root", default="data/archive")
    a2.add_argument("--simplified", action="store_true",
                    help="the publisher's simplified geometry (display grade)")
    a2.add_argument("--max-bytes", type=int, default=256 * 1024 * 1024)
    a3 = asub.add_parser("list", help="latest recorded decision per unit")
    a3.add_argument("--decision", choices=["admitted", "quarantined"])
    p.set_defaults(fn=cmd_admit)

    p = sub.add_parser("region", help="regional offline packages "
                       "(.mrregion, GEO-0011 M9-K)")
    rsub = p.add_subparsers(dest="sub", required=True)
    rb = rsub.add_parser("build", help="build a .mrregion package")
    rb.add_argument("--region-id", required=True)
    rb.add_argument("--name", required=True)
    rb.add_argument("--bbox", required=True,
                    help="west,south,east,north")
    rb.add_argument("--out", required=True, help="output .mrregion path")
    rb.add_argument("--raster-only", action="store_true")
    rb.add_argument("--vector-only", action="store_true")
    rb.add_argument("--subset", action="store_true",
                    help="spatially subset artifacts to --bbox (schema 2.0)")
    rb.set_defaults(fn=cmd_region)
    rv = rsub.add_parser("verify", help="verify a .mrregion package")
    rv.add_argument("package")
    rv.add_argument("--deep", action="store_true",
                    help="also re-check subsetting (tiles inside bounds, "
                         "counts, raster window)")
    rv.set_defaults(fn=cmd_region)
    rd = rsub.add_parser("define", help="register a region")
    rd.add_argument("--region-id", required=True)
    rd.add_argument("--name", required=True)
    rd.add_argument("--bbox", required=True, help="west,south,east,north")
    rd.add_argument("--country", action="append",
                    help="ISO alpha-2 (repeatable)")
    rd.add_argument("--description")
    rd.set_defaults(fn=cmd_region)
    rr = rsub.add_parser("release", help="build + verify + register the "
                         "next version of a region's package")
    rr.add_argument("--region-id", required=True)
    rr.add_argument("--raster-only", action="store_true")
    rr.add_argument("--vector-only", action="store_true")
    rr.set_defaults(fn=cmd_region)
    ra = rsub.add_parser("activate", help="activate a region release "
                         "(retires only that region's previous one)")
    ra.add_argument("release_id")
    ra.add_argument("--reason")
    ra.set_defaults(fn=cmd_region)
    rl = rsub.add_parser("list", help="regions + active release + state")
    rl.set_defaults(fn=cmd_region)
    rs = rsub.add_parser("releases", help="all releases of a region")
    rs.add_argument("--region-id", required=True)
    rs.set_defaults(fn=cmd_region)

    p = sub.add_parser(
        "route-verify",
        help="routing differential verification helpers (research)",
    )
    rvsub = p.add_subparsers(dest="sub", required=True)
    rvp = rvsub.add_parser(
        "plan",
        help="list differential suites including map-match/alternatives",
    )
    rvp.set_defaults(fn=cmd_route_verify)
    rvc = rvsub.add_parser(
        "compose",
        help="compose JSON differential row batches into one report",
    )
    rvc.add_argument("--turn-json", default=None)
    rvc.add_argument("--oneway-json", default=None)
    rvc.add_argument("--disconnected-json", default=None)
    rvc.add_argument(
        "--map-match-json", default=None,
        help="JSON list of map_match payloads or QC summaries")
    rvc.add_argument(
        "--alternatives-json", default=None,
        help="JSON list of find_alternatives results or QC summaries")
    rvc.set_defaults(fn=cmd_route_verify)

    p = sub.add_parser(
        "geo-compute",
        help="XYZ region planning for partitioned geographic compute",
    )
    gcsub = p.add_subparsers(dest="sub", required=True)
    gcp = gcsub.add_parser(
        "plan-regions",
        help="enumerate XYZ cells covering a bbox (capped; no planet dump)",
    )
    gcp.add_argument("--base-zoom", type=int, required=True)
    gcp.add_argument(
        "--bbox", required=True,
        help="west,south,east,north degrees")
    gcp.add_argument("--max-regions", type=int, default=65_536)
    gcp.set_defaults(fn=cmd_geo_compute)
    gcs = gcsub.add_parser(
        "plan-shards",
        help="pack XYZ regions into memory-bounded shards (no H3/S2)",
    )
    gcs.add_argument("--base-zoom", type=int, required=True)
    gcs.add_argument(
        "--bbox", required=True,
        help="west,south,east,north degrees")
    gcs.add_argument("--max-regions-per-shard", type=int, default=64)
    gcs.add_argument("--max-regions", type=int, default=4_096)
    gcs.add_argument("--max-shards", type=int, default=1_024)
    gcs.set_defaults(fn=cmd_geo_compute)
    gch = gcsub.add_parser(
        "plan-hierarchy",
        help="parent/child XYZ hierarchy links (no H3/S2)",
    )
    gch.add_argument(
        "--regions-json", required=True,
        help="JSON list of region ids or {region_ids:[...]}")
    gch.add_argument("--include-children", action="store_true")
    gch.add_argument("--dirty-ancestors", action="store_true")
    gch.add_argument("--max-nodes", type=int, default=65_536)
    gch.set_defaults(fn=cmd_geo_compute)
    gca = gcsub.add_parser(
        "assign-points",
        help="assign lon/lat points to XYZ regions + balance summary",
    )
    gca.add_argument("--base-zoom", type=int, required=True)
    gca.add_argument(
        "--points-json", required=True,
        help="JSON list or {points:[...]} of {lon,lat} records")
    gca.set_defaults(fn=cmd_geo_compute)
    gcb = gcsub.add_parser(
        "regions-for-bbox",
        help="cross-region fan-out plan for a query bbox",
    )
    gcb.add_argument("--base-zoom", type=int, required=True)
    gcb.add_argument("--bbox", required=True,
                     help="west,south,east,north (use --bbox=... if negative)")
    gcb.add_argument("--max-regions", type=int, default=4096)
    gcb.set_defaults(fn=cmd_geo_compute)
    gcp2 = gcsub.add_parser(
        "regions-for-point",
        help="single region containing a lon,lat point",
    )
    gcp2.add_argument("--base-zoom", type=int, required=True)
    gcp2.add_argument("--point", required=True, help="lon,lat")
    gcp2.set_defaults(fn=cmd_geo_compute)

    p = sub.add_parser(
        "job-protocol",
        help="durable acquire job tickets (retry budget / DLQ; no bus)",
    )
    jpsub = p.add_subparsers(dest="sub", required=True)
    jpn = jpsub.add_parser("new", help="mint a pending ticket")
    jpn.add_argument("--kind", required=True)
    jpn.add_argument("--dataset-id", default=None)
    jpn.add_argument("--payload-json", default=None)
    jpn.add_argument("--idempotency-key", default=None)
    jpn.add_argument("--max-attempts", type=int, default=3)
    jpn.add_argument("--retry-budget-s", type=float, default=3600.0)
    jpn.add_argument("--out", default=None, help="optional ticket file path")
    jpn.set_defaults(fn=cmd_job_protocol)
    jpv = jpsub.add_parser("validate", help="validate a ticket JSON file")
    jpv.add_argument("ticket_json")
    jpv.set_defaults(fn=cmd_job_protocol)
    jpf = jpsub.add_parser("fail", help="apply failure / DLQ transition")
    jpf.add_argument("ticket_json")
    jpf.add_argument("--error", required=True)
    jpf.add_argument("--out", default=None)
    jpf.add_argument("--dlq", default=None, help="NDJSON dead-letter path")
    jpf.set_defaults(fn=cmd_job_protocol)
    jpd = jpsub.add_parser(
        "dlq-plan",
        help="inventory dead-letter tickets; quarantine/replay plan only",
    )
    jpd.add_argument("--ticket-dir", required=True)
    jpd.add_argument("--glob", default="*.json")
    jpd.add_argument(
        "--allow-replay", action="store_true",
        help="mark eligible tickets for replay (still not executed)")
    jpd.set_defaults(fn=cmd_job_protocol)

    p = sub.add_parser(
        "worker-registry",
        help="file-based acquire worker heartbeats (no Kafka/NATS/gRPC)",
    )
    wrsub = p.add_subparsers(dest="sub", required=True)
    wr_root = dict(default="data/worker_registry",
                   help="directory of *.worker.json heartbeats")
    wr_ttl = dict(type=float, default=60.0, help="heartbeat TTL seconds")
    wrr = wrsub.add_parser("register")
    wrr.add_argument("worker_id")
    wrr.add_argument("--root", **wr_root)
    wrr.add_argument("--ttl", **wr_ttl)
    wrr.add_argument("--capability", action="append", default=None)
    wrr.set_defaults(fn=cmd_worker_registry)
    wrh = wrsub.add_parser("heartbeat")
    wrh.add_argument("worker_id")
    wrh.add_argument("--root", **wr_root)
    wrh.add_argument("--ttl", **wr_ttl)
    wrh.set_defaults(fn=cmd_worker_registry)
    wru = wrsub.add_parser("unregister")
    wru.add_argument("worker_id")
    wru.add_argument("--root", **wr_root)
    wru.add_argument("--ttl", **wr_ttl)
    wru.set_defaults(fn=cmd_worker_registry)
    wrl = wrsub.add_parser("list")
    wrl.add_argument("--root", **wr_root)
    wrl.add_argument("--ttl", **wr_ttl)
    wrl.set_defaults(fn=cmd_worker_registry)
    wrp = wrsub.add_parser("purge-stale")
    wrp.add_argument("--root", **wr_root)
    wrp.add_argument("--ttl", **wr_ttl)
    wrp.add_argument(
        "--apply", action="store_true",
        help="actually delete expired heartbeat files (default dry-run)")
    wrp.set_defaults(fn=cmd_worker_registry)

    p = sub.add_parser(
        "search-relevance",
        help="offline fixture relevance eval (hit@k / MRR; not live traffic)",
    )
    p.add_argument(
        "--cases-json", required=True,
        help="JSON list or {cases:[...]} of {expected_ids, results|hits}")
    p.add_argument("--ks", default="1,5,10", help="comma-separated k values")
    p.set_defaults(fn=cmd_search_relevance)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
