"""STAC Item/Collection export for raster assets (GEO-0009 / M7).

Emits STAC 1.1.0-shaped documents for Meridian-managed raster assets.
Meridian-internal fields (licence domains, processing lineage, object
locator checksums) live under the ``meridian`` extension namespace so
the document stays consumable by standard STAC tooling while preserving
the fields Meridian's governance model requires.

This is a faithful *representation*, not a claim of STAC API conformance
— there is no /search endpoint here.
"""
from __future__ import annotations

STAC_VERSION = "1.1.0"
STAC_EXTENSIONS = [
    "https://stac-extensions.github.io/projection/v1.1.0/schema.json",
    "https://stac-extensions.github.io/raster/v1.1.0/schema.json",
    "https://stac-extensions.github.io/file/v2.1.0/schema.json",
]


def _bounds_polygon(meta: dict) -> dict:
    b = meta["bounds"]
    w, s, e, n = b["west"], b["south"], b["east"], b["north"]
    return {"type": "Polygon", "coordinates": [[
        [w, s], [e, s], [e, n], [w, n], [w, s]]]} \
        if w <= e else {"type": "MultiPolygon", "coordinates": [[
            [[w, s], [180, s], [180, n], [w, n], [w, s]],
            [[-180, s], [e, s], [e, n], [-180, n], [-180, s]]]]}


def asset_to_stac_item(asset: dict, tileset_url: str | None = None
                       ) -> dict:
    """Build a STAC Item from a raster_assets row (dict with metadata).

    ``asset`` keys: asset_id, asset_key, dataset_id, collection_id,
    version, cog_locator, cog_sha256, cog_size_bytes, metadata,
    licence_domains, attribution, created_at.
    """
    meta = asset.get("metadata") or {}
    b = meta["bounds"]
    geom = _bounds_polygon(meta)
    href = asset["cog_locator"]
    item = {
        "type": "Feature",
        "stac_version": STAC_VERSION,
        "stac_extensions": STAC_EXTENSIONS,
        "id": f"{asset['asset_key']}/v{asset['version']}",
        "geometry": geom,
        "bbox": [min(b["west"], b["east"]), b["south"],
                 max(b["west"], b["east"]), b["north"]],
        "properties": {
            "datetime": meta.get("acquired_at"),
            "start_datetime": (meta.get("valid_time") or {}).get("start"),
            "end_datetime": (meta.get("valid_time") or {}).get("end"),
            "title": meta.get("title") or asset["asset_key"],
            "description": meta.get("description", ""),
            "proj:epsg": meta.get("crs_epsg") or _epsg_from_crs(
                meta.get("crs")),
            "proj:geometry": meta.get("transform"),
            "proj:bbox": [b["west"], b["south"], b["east"], b["north"]],
            "proj:shape": [meta["height"], meta["width"]],
            "raster:bands": [
                {"name": bnd.get("name"),
                 "data_type": bnd.get("data_type") or meta["data_type"],
                 "nodata": bnd.get("nodata", meta.get("nodata")),
                 "spatial_resolution": meta["pixel_size"]["x"],
                 "scale": bnd.get("scale", meta.get("scale", 1.0)),
                 "offset": bnd.get("offset", meta.get("offset", 0.0)),
                 "unit": bnd.get("unit")}
                for bnd in meta.get("bands", [])],
        },
        "assets": {
            "cog": {
                "href": href,
                "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                "roles": ["data"],
                "title": f"Cloud-Optimized GeoTIFF — {asset['asset_key']}",
            },
        },
        "links": [
            {"rel": "self", "href": f"/v1/raster/assets/{asset['asset_id']}"},
            {"rel": "collection",
             "href": f"/v1/raster/collections/"
                     f"{asset.get('collection_id') or asset['dataset_id']}"},
            {"rel": "license",
             "href": "https://meridian.local/licence/" +
                     ",".join(asset.get("licence_domains") or ["open"])},
        ],
        "meridian": {
            "asset_id": asset["asset_id"],
            "asset_key": asset["asset_key"],
            "dataset_id": asset["dataset_id"],
            "version": asset["version"],
            "licence_domains": asset.get("licence_domains") or [],
            "attribution": asset.get("attribution"),
            "checksum": {"algorithm": "sha256",
                         "value": asset["cog_sha256"]},
            "size_bytes": asset["cog_size_bytes"],
            "processing": meta.get("processing"),
            "source": meta.get("source"),
            "quality": meta.get("quality"),
        },
    }
    if tileset_url:
        item["assets"]["tiles"] = {
            "href": tileset_url, "type": "image/png",
            "roles": ["tiles"], "title": "Rendered raster tiles (PNG)"}
    return item


def collection_document(collection_id: str, items: list[dict],
                        title: str | None = None,
                        description: str | None = None) -> dict:
    """Minimal STAC Collection for a set of items."""
    bboxes = [it["bbox"] for it in items if it.get("bbox")]
    if bboxes:
        bbox = [min(b[0] for b in bboxes), min(b[1] for b in bboxes),
                max(b[2] for b in bboxes), max(b[3] for b in bboxes)]
    else:
        bbox = None
    return {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "stac_extensions": STAC_EXTENSIONS,
        "id": collection_id,
        "title": title or collection_id,
        "description": description or "",
        "license": "other",   # per-item meridian.licence_domains govern
        "extent": {
            "spatial": {"bbox": [bbox] if bbox else []},
            "temporal": {"interval": [[None, None]]},
        },
        "links": [{"rel": "self",
                   "href": f"/v1/raster/collections/{collection_id}"},
                  {"rel": "items",
                   "href": f"/v1/raster/collections/{collection_id}/items"}],
    }


def _epsg_from_crs(crs: str | None) -> int | None:
    if not crs:
        return None
    import re
    m = re.search(r"(?:EPSG[:/])?(\d{4,5})", crs, re.I)
    return int(m.group(1)) if m else None
