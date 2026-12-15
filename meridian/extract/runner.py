"""Extraction runner: archived bytes -> extraction_run + source_records."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..canonical.service import CanonicalService
from . import adapters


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
            for rec in records:
                try:
                    srid, inserted = svc.record_source_record(
                        run_id, dataset_id, snap, rec.source_native_id,
                        adapter, meta["version"], rec.attributes, licence_domain,
                        release_id=release_id, asset_id=asset_id,
                        record_locator=rec.record_locator,
                        geometry_wkb=_geom_wkb(rec),
                        geometry_format="geojson" if rec.geometry else None,
                        source_crs=(rec.geometry or {}).get("source_crs"),
                        axis_order=(rec.geometry or {}).get("axis_order"))
                    if inserted:
                        accepted += 1
                    warnings.extend(rec.warnings)
                except Exception as exc:  # one bad record must not kill run
                    rejected += 1
                    warnings.append(f"record {rec.source_native_id}: {exc}")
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
