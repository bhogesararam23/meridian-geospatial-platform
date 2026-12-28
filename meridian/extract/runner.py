"""Extraction runner: archived bytes -> extraction_run + source_records."""
from __future__ import annotations

import hashlib
from pathlib import Path

import psycopg

from ..canonical.service import CanonicalService
from . import adapters

STAGE_BATCH = 500


def run_extraction(conn, data: bytes, *, dataset_id: str, adapter: str = "geojson",
                   licence_domain: str, snapshot_sha256: str | None = None,
                   release_id: str | None = None, asset_id: str | None = None,
                   actor: str = "meridian/extract",
                   **adapter_kwargs) -> dict:
    """Execute one extraction run. Idempotent per (dataset, snapshot, native id,
    adapter, adapter_version): re-running yields zero new source_records."""
    from ..observability import incr
    if adapter not in adapters.ADAPTERS:
        msg = (f"unknown adapter {adapter!r}; "
               f"available: {sorted(adapters.ADAPTERS)}")
        load_err = adapters.ADAPTER_IMPORT_ERRORS.get(adapter)
        if load_err:
            msg += f" (failed to load at startup: {load_err})"
        raise ValueError(msg)
    meta = adapters.ADAPTERS[adapter]
    actual = hashlib.sha256(data).hexdigest()
    if snapshot_sha256 is not None and snapshot_sha256 != actual:
        raise ValueError(
            f"snapshot_sha256 mismatch: declared {snapshot_sha256} but "
            f"payload hashes to {actual} — refusing to record under a "
            "false snapshot identity")
    snap = actual
    svc = CanonicalService(conn, actor=actor)
    run_id = svc.begin_extraction(
        snap, dataset_id, adapter, meta["version"], adapters.SCHEMA_MAP_VERSION,
        release_id=release_id, asset_id=asset_id)

    warnings: list[str] = []
    accepted = rejected = 0
    seen = 0
    try:
        # savepoint: a mid-run failure must not poison the transaction —
        # the 'failed' run record below still needs a live transaction
        with conn.transaction():
            records, w = _dispatch(adapter, data, adapter_kwargs)
            warnings.extend(w)
            seen = len(records)
            common = {
                "run_id": run_id, "dataset_id": dataset_id,
                "snapshot_sha256": snap, "adapter": adapter,
                "adapter_version": meta["version"],
                "licence_domain": licence_domain,
                "release_id": release_id, "asset_id": asset_id}
            for i in range(0, len(records), STAGE_BATCH):
                a, r, w = _stage_batch(
                    conn, svc, records[i:i + STAGE_BATCH], common)
                accepted += a
                rejected += r
                warnings.extend(w)
            svc.finish_extraction(run_id, "completed", seen, accepted,
                                  rejected, warnings=warnings)
        incr("extraction.records_accepted", accepted)
        incr("extraction.records_rejected", rejected)
        incr("extraction.runs.completed")
    except Exception as exc:
        svc.finish_extraction(run_id, "failed", seen, accepted, rejected,
                              warnings=warnings, error=str(exc))
        incr("extraction.runs.failed")
        raise
    return {"run_id": run_id, "snapshot_sha256": snap, "adapter": adapter,
            "adapter_version": meta["version"], "records_seen": seen,
            "records_accepted": accepted, "records_rejected": rejected,
            "warnings": warnings}


def _stage_batch(conn, svc: CanonicalService, records: list,
                 common: dict) -> tuple[int, int, list[str]]:
    """Stage one batch; returns (inserted, rejected, warnings).

    One statement covers the batch. If the database refuses it, the batch
    is replayed one record at a time, each in its own savepoint, so a value
    only the server can reject costs that record and not the run."""
    try:
        with conn.transaction():
            inserted = svc.record_source_records(
                [_staging_row(rec) for rec in records], **common)
        return inserted, 0, [w for rec in records for w in rec.warnings]
    except Exception:  # noqa: BLE001 — isolate the offending record below
        inserted = rejected = 0
        warnings: list[str] = []
        for rec in records:
            try:
                with conn.transaction():
                    inserted += svc.record_source_records(
                        [_staging_row(rec)], **common)
                warnings.extend(rec.warnings)
            except psycopg.OperationalError:
                raise  # connection-level: not this record's fault
            except Exception as exc:  # noqa: BLE001 — one bad record
                rejected += 1
                warnings.append(f"record {rec.source_native_id}: {exc}")
        return inserted, rejected, warnings


def _staging_row(rec) -> dict:
    geometry = rec.geometry or {}
    return {
        "source_native_id": rec.source_native_id,
        "record_locator": rec.record_locator,
        "attributes": rec.attributes,
        "geometry_wkb": _geom_wkb(rec),
        "geometry_format": "geojson" if rec.geometry else None,
        "source_crs": geometry.get("source_crs"),
        "axis_order": geometry.get("axis_order"),
    }


def _dispatch(adapter: str, data: bytes, kwargs: dict):
    """Uniform adapter interface: fn(data, **kwargs) -> (records, warnings)."""
    if adapter == "geojson":
        return adapters.extract_geojson(data, **kwargs)
    if adapter == "csv":
        return adapters.extract_csv(data, **kwargs)
    if adapter == "gpkg":
        from . import gpkg
        return gpkg.extract_gpkg(data, **kwargs)
    if adapter == "geoparquet":
        from . import geoparquet
        return geoparquet.extract_geoparquet(data, **kwargs)
    if adapter == "shapefile":
        from . import shapefile
        return shapefile.extract_shapefile(data, **kwargs)
    if adapter == "geonames":
        from . import geonames
        return geonames.extract_geonames(data, **kwargs)
    return [], [f"adapter {adapter} has no runner branch"]


def _geom_wkb(rec) -> bytes | None:
    if not rec.geometry:
        return None
    from ..canonical.geometry import geojson_to_wkb
    try:
        return geojson_to_wkb(rec.geometry["payload"])
    except Exception:
        return None


def run_extraction_from_file(conn, path: str | Path, **kwargs) -> dict:
    return run_extraction(conn, Path(path).read_bytes(), **kwargs)
