"""Raster ingest workflow stages (GEO-0009 / M7, Workstream H).

Pipeline ``raster_ingest``: inspect -> convert/pin -> validate ->
register tileset -> activate. Every stage is idempotent — replays
return the same asset/tileset rows via the (asset_key, version) and
(tileset_key, generation) conflict handling in RasterService.
"""
from __future__ import annotations

from ..workflow.engine import StageDef
from ..workflow.errors import PermanentError


def raster_inspect(ctx) -> dict:
    """Build schema-valid metadata from the source without storing."""
    from .service import build_metadata, gdal_path_for_source
    inp = ctx.input or {}
    src = inp.get("source")
    if not src:
        raise PermanentError("raster_ingest requires 'source'")
    meta = build_metadata(
        gdal_path_for_source(src),
        acquired_at=inp.get("acquired_at"),
        source=inp.get("source_meta"),
        processing_params=inp.get("processing_params"),
        extra=inp.get("extra_meta"))
    return {"metadata": meta,
            "width": meta["width"], "height": meta["height"],
            "band_count": meta["band_count"]}


def raster_ingest(ctx) -> dict:
    """Ingest + COG-pin the source into raster_assets (validated)."""
    from .service import RasterService, RasterError
    inp = ctx.input or {}
    for k in ("source", "dataset_id", "asset_key"):
        if not inp.get(k):
            raise PermanentError(f"raster_ingest requires '{k}'")
    try:
        res = RasterService(ctx.conn,
                            actor=f"raster/{ctx.workflow_id}").ingest(
            inp["source"], dataset_id=inp["dataset_id"],
            asset_key=inp["asset_key"],
            version=int(inp.get("version", 1)),
            licence_domains=inp.get("licence_domains"),
            attribution=inp.get("attribution"),
            acquired_at=inp.get("acquired_at"),
            source_meta=inp.get("source_meta"),
            processing_params=inp.get("processing_params"),
            extra_meta=inp.get("extra_meta"),
            convert_cog=bool(inp.get("convert_cog", True)))
    except RasterError as exc:
        raise PermanentError(str(exc))
    out = dict(inp)
    out["asset_id"] = res["asset_id"]
    out["cog_sha256"] = res["sha256"]
    return out


def raster_register(ctx) -> dict:
    """Register the serving tileset over the validated asset."""
    from .service import RasterService, RasterError
    inp = ctx.input or {}
    asset_id = inp.get("asset_id")
    if not asset_id:
        raise PermanentError("raster_register requires 'asset_id'")
    tileset_key = inp.get("tileset_key") or f"{inp.get('asset_key')}-tiles"
    try:
        res = RasterService(ctx.conn,
                            actor=f"raster/{ctx.workflow_id}").register_tileset(
            asset_id, tileset_key,
            config=inp.get("tileset_config") or {},
            min_zoom=int(inp.get("min_zoom", 0)),
            max_zoom=int(inp.get("max_zoom", 14)),
            generation=int(inp.get("generation", 1)))
    except RasterError as exc:
        raise PermanentError(str(exc))
    out = dict(inp)
    out.update(res)
    return out


def raster_activate(ctx) -> dict:
    """Checksum-verify and activate the tileset (retires predecessor)."""
    from .service import RasterService, RasterError
    inp = ctx.input or {}
    tileset_key = inp.get("tileset_key")
    if not tileset_key:
        raise PermanentError("raster_activate requires 'tileset_key'")
    try:
        res = RasterService(ctx.conn,
                            actor=f"raster/{ctx.workflow_id}").activate_tileset(
            tileset_key, generation=int(inp.get("generation", 1)))
    except RasterError as exc:
        raise PermanentError(str(exc))
    out = dict(inp)
    out["activate"] = res
    return out


RASTER_PIPELINES = {
    "raster_ingest": [
        StageDef("raster_inspect", raster_inspect, max_attempts=2),
        StageDef("raster_ingest", raster_ingest, max_attempts=2),
        StageDef("raster_register", raster_register, max_attempts=2),
        StageDef("raster_activate", raster_activate, max_attempts=3),
    ],
}
