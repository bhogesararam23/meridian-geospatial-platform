"""Raster ingest workflow stages (GEO-0009 / M7, Workstream H).

Pipeline ``raster_ingest``: inspect -> convert/pin -> validate ->
register tileset -> activate. Every stage is idempotent — replays
return the same asset/tileset rows via the (asset_key, version) and
(tileset_key, generation) conflict handling in RasterService.
"""
from __future__ import annotations

from ..workflow.engine import StageDef
from ..workflow.errors import PermanentError


def _inp(ctx) -> dict:
    """Workflow input overlaid with the outputs of the stages that already
    completed, in order. The engine hands every stage only the workflow input;
    earlier outputs arrive via ctx.prior_outputs, so a stage that needs the
    previous stage's result (asset_id, derivative source, ...) must merge it —
    reading ctx.input alone made raster_register/raster_activate (and the
    derivative pipelines) fail in a real workflow run."""
    merged = dict(ctx.input or {})
    for out in (getattr(ctx, "prior_outputs", None) or {}).values():
        if isinstance(out, dict):
            merged.update(out)
    return merged


def raster_inspect(ctx) -> dict:
    """Admit+archive the source, then build schema-valid metadata.

    Remotes never open via /vsicurl/; they go through the same
    rights/SSRF/archive path as ``RasterService.ingest`` (issue #29).
    """
    from ..acquire.engine import DATASETS_DIR, load_card
    from ..acquire.policy import PolicyDenied, require_eligible
    from ..acquire.urlsafety import UrlSafetyError
    from ..archive.store import ArchiveStore
    from .service import (DEFAULT_ARCHIVE_ROOT, RasterError,
                          admit_raster_source, build_metadata)
    inp = ctx.input or {}
    src = inp.get("source")
    dataset_id = inp.get("dataset_id")
    if not src:
        raise PermanentError("raster_ingest requires 'source'")
    if not dataset_id:
        raise PermanentError("raster_ingest requires 'dataset_id'")
    ds_dir = inp.get("datasets_dir", DATASETS_DIR)
    try:
        card = load_card(ds_dir, dataset_id)
        require_eligible(card)
        snap = admit_raster_source(
            src, dataset_id=dataset_id,
            archive=ArchiveStore(inp.get("archive_root",
                                         DEFAULT_ARCHIVE_ROOT)),
            allow_http=bool(inp.get("allow_http", False)),
            max_bytes=int(inp.get("max_bytes", 8 * 1024 ** 3)))
    except (PolicyDenied, UrlSafetyError, RasterError) as exc:
        raise PermanentError(f"raster inspect denied: {exc}") from exc
    meta = build_metadata(
        snap["path"],
        acquired_at=inp.get("acquired_at"),
        source=inp.get("source_meta"),
        processing_params=inp.get("processing_params"),
        extra=inp.get("extra_meta"))
    return {"metadata": meta,
            "width": meta["width"], "height": meta["height"],
            "band_count": meta["band_count"],
            "source": snap["path"],
            "original_source": src,
            "source_snapshot": {
                "sha256": snap["sha256"],
                "size_bytes": snap["size_bytes"],
                "final_url": snap["final_url"],
                "archive_path": snap["path"],
            }}


def raster_ingest(ctx) -> dict:
    """Ingest + COG-pin the source into raster_assets (validated)."""
    from ..acquire.policy import PolicyDenied
    from ..acquire.urlsafety import UrlSafetyError
    from .service import DEFAULT_ARCHIVE_ROOT, RasterService, RasterError
    inp = _inp(ctx)
    for k in ("source", "dataset_id", "asset_key"):
        if not inp.get(k):
            raise PermanentError(f"raster_ingest requires '{k}'")
    source_meta = dict(inp.get("source_meta") or {})
    if inp.get("original_source") and "original_locator" not in source_meta:
        source_meta["original_locator"] = inp["original_source"]
    try:
        res = RasterService(ctx.conn,
                            actor=f"raster/{ctx.workflow_id}").ingest(
            inp["source"], dataset_id=inp["dataset_id"],
            asset_key=inp["asset_key"],
            version=int(inp.get("version", 1)),
            licence_domains=inp.get("licence_domains"),
            attribution=inp.get("attribution"),
            acquired_at=inp.get("acquired_at"),
            source_meta=source_meta,
            processing_params=inp.get("processing_params"),
            extra_meta=inp.get("extra_meta"),
            convert_cog=bool(inp.get("convert_cog", True)),
            datasets_dir=inp.get("datasets_dir"),
            archive_root=inp.get("archive_root", DEFAULT_ARCHIVE_ROOT),
            allow_http=bool(inp.get("allow_http", False)),
            max_bytes=inp.get("max_bytes"))
    except (RasterError, PolicyDenied, UrlSafetyError) as exc:
        raise PermanentError(str(exc)) from exc
    out = dict(inp)
    out["asset_id"] = res["asset_id"]
    out["cog_sha256"] = res["sha256"]
    snap = (res.get("metadata") or {}).get("source", {}).get(
        "source_snapshot")
    if snap:
        out["source_snapshot"] = snap
    return out


def raster_register(ctx) -> dict:
    """Register the serving tileset over the validated asset."""
    from .service import RasterService, RasterError
    inp = _inp(ctx)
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
        raise PermanentError(str(exc)) from exc
    out = dict(inp)
    out.update(res)
    return out


def terrain_compute(ctx) -> dict:
    """Compute a terrain derivative (hillshade|slope|aspect) of a
    registered single-band elevation asset into a GeoTIFF that the
    standard ingest/register/activate stages then publish (GEO-0011
    M9 §11.2). Block-wise Horn 3x3 — bounded memory regardless of DEM
    size; nodata propagates one pixel."""
    import os
    import tempfile
    from .service import gdal_path_for_locator
    from . import terrain as tr
    inp = ctx.input or {}
    asset_id = inp.get("asset_id")
    kind = inp.get("kind")
    if not asset_id:
        raise PermanentError("raster_terrain requires 'asset_id'")
    if kind not in ("hillshade", "slope", "aspect"):
        raise PermanentError(
            "raster_terrain 'kind' must be hillshade|slope|aspect")
    row = ctx.conn.execute(
        "SELECT asset_id, cog_locator, metadata FROM raster_assets"
        " WHERE asset_id=%s", (asset_id,)).fetchone()
    if not row:
        raise PermanentError(f"raster asset {asset_id} not found")
    meta = row[2] or {}
    if int(meta.get("band_count") or 0) != 1:
        raise PermanentError(
            "terrain derivatives require a single-band elevation "
            f"asset, got band_count={meta.get('band_count')}")
    src = gdal_path_for_locator(row[1])
    fd, tmp = tempfile.mkstemp(prefix="meridian-terrain-",
                               suffix=f".{kind}.tif")
    os.close(fd)
    az = float(inp.get("azimuth", 315.0))
    alt = float(inp.get("altitude", 45.0))
    try:
        info = tr.terrain_derivative(src, tmp, kind,
                                     azimuth=az, altitude=alt)
    except Exception as exc:  # noqa: BLE001 — surface as stage error
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise PermanentError(f"terrain derivative failed: {exc}") from exc
    deriv = {"kind": kind, "derivative_of": asset_id,
             "algorithm": "horn-3x3-blockwise",
             "params": {"azimuth": az, "altitude": alt},
             "output": {k: info.get(k) for k in
                        ("width", "height", "bounds", "crs_epsg")}}
    out = dict(inp)
    out["source"] = tmp
    out["terrain"] = deriv
    out["extra_meta"] = {**(inp.get("extra_meta") or {}),
                         "derivative": deriv}
    return out


def index_compute(ctx) -> dict:
    """Compute a spectral index (ndvi|ndwi) over a lon/lat window of a
    multi-band scene into a GeoTIFF that the standard ingest/register/activate
    stages then publish (GEO-0011 M9-I).

    Input: dataset_id (must be acquisition-eligible), index, bounds,
    bands {name: {path, scale, offset, nodata?}}, scl? {path},
    scene {...provenance...}, max_negative_fraction?. Fails PERMANENTLY if the
    dataset card is not eligible or the declared offset contradicts the pixels
    (OffsetInconsistent) — never publishes a plausible-looking wrong raster."""
    import os
    import tempfile
    from ..acquire.engine import DATASETS_DIR, load_card
    from ..acquire.policy import check_eligibility
    from . import indices as ix
    inp = ctx.input or {}
    for k in ("dataset_id", "index", "bounds", "bands"):
        if not inp.get(k):
            raise PermanentError(f"raster_index requires '{k}'")
    card = load_card(inp.get("datasets_dir", DATASETS_DIR), inp["dataset_id"])
    reasons = check_eligibility(card)
    if reasons:
        raise PermanentError(f"dataset not eligible: {'; '.join(reasons)}")
    fd, tmp = tempfile.mkstemp(prefix="meridian-index-", suffix=f".{inp['index']}.tif")
    os.close(fd)
    try:
        info = ix.compute_index_cog(
            inp["index"], inp["bands"], inp["bounds"], tmp, scl=inp.get("scl"),
            max_negative_fraction=float(inp.get("max_negative_fraction", 0.10)))
    except (ix.OffsetInconsistent, ValueError) as exc:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise PermanentError(f"index computation refused: {exc}") from exc
    deriv = {"kind": inp["index"], "algorithm": "normalised-difference-blockwise",
             "scene": inp.get("scene"), "bounds": inp["bounds"],
             "inputs": info["inputs"], "scl_usable": info["scl_usable"],
             "quality": {k: info[k] for k in ("pixels", "valid_pixels", "valid_fraction",
                                              "negative_fraction_of_usable", "masked", "stats")}}
    out = dict(inp)
    out["source"] = tmp
    out["index_result"] = deriv["quality"]
    out["extra_meta"] = {**(inp.get("extra_meta") or {}), "derivative": deriv}
    return out


def raster_activate(ctx) -> dict:
    """Checksum-verify and activate the tileset (retires predecessor)."""
    from .service import RasterService, RasterError
    inp = _inp(ctx)
    tileset_key = inp.get("tileset_key")
    if not tileset_key:
        raise PermanentError("raster_activate requires 'tileset_key'")
    try:
        res = RasterService(ctx.conn,
                            actor=f"raster/{ctx.workflow_id}").activate_tileset(
            tileset_key, generation=int(inp.get("generation", 1)))
    except RasterError as exc:
        raise PermanentError(str(exc)) from exc
    # clean up terrain_compute's temp GeoTIFF — the derivative COG is
    # now pinned in the object store by raster_ingest
    import os
    src = inp.get("source") or ""
    if os.path.basename(src).startswith(("meridian-terrain-", "meridian-index-")):
        try:
            os.unlink(src)
        except OSError:
            pass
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
    # spectral index (NDVI/NDWI) -> standard ingest path (GEO-0011 M9-I)
    "raster_index": [
        StageDef("index_compute", index_compute, max_attempts=2),
        StageDef("raster_ingest", raster_ingest, max_attempts=2),
        StageDef("raster_register", raster_register, max_attempts=2),
        StageDef("raster_activate", raster_activate, max_attempts=3),
    ],
    # terrain derivative -> standard ingest path (GEO-0011 §11.2)
    "raster_terrain": [
        StageDef("terrain_compute", terrain_compute, max_attempts=2),
        StageDef("raster_ingest", raster_ingest, max_attempts=2),
        StageDef("raster_register", raster_register, max_attempts=2),
        StageDef("raster_activate", raster_activate, max_attempts=3),
    ],
}
