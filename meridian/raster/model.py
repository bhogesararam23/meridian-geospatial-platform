"""Raster asset metadata contract (GEO-0009 / M7, Workstream D).

Every published raster asset carries a STAC-shaped metadata document.
This module defines the JSON-Schema-validated subset Meridian requires
— deliberately smaller than full STAC, but STAC-compatible in field
names so items can be exchanged without lossy mapping.

Validation is strict on the fields Meridian serves tiles from; extra
STAC fields pass through untouched.
"""
from __future__ import annotations

RASTER_METADATA_SCHEMA_VERSION = "meridian.raster/1.0"

# JSON Schema (draft 2020-12 style, validated by jsonschema lib already
# in requirements). Required keys are the serving-critical subset.
RASTER_METADATA_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": [
        "schema_version", "bounds", "crs", "width", "height",
        "band_count", "bands", "data_type", "nodata",
        "pixel_size", "transform", "acquired_at", "processing",
    ],
    "properties": {
        "schema_version": {"const": RASTER_METADATA_SCHEMA_VERSION},
        "bounds": {
            "type": "object",
            "required": ["west", "south", "east", "north"],
            "properties": {
                "west": {"type": "number"}, "south": {"type": "number"},
                "east": {"type": "number"}, "north": {"type": "number"},
            },
            "additionalProperties": True,
        },
        "crs": {"type": "string", "minLength": 1},
        "axis_order": {"enum": ["lon_lat", "lat_lon", "xy", "unknown"]},
        "width": {"type": "integer", "minimum": 1},
        "height": {"type": "integer", "minimum": 1},
        "band_count": {"type": "integer", "minimum": 1},
        "bands": {
            "type": "array", "minItems": 1,
            "items": {
                "type": "object",
                "required": ["name"],
                "properties": {
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "data_type": {"type": "string"},
                    "nodata": {"type": ["number", "string", "null"]},
                    "scale": {"type": "number"},
                    "offset": {"type": "number"},
                    "unit": {"type": "string"},
                    "wavelength": {"type": "number"},
                    "full_width_half_max": {"type": "number"},
                },
                "additionalProperties": True,
            },
        },
        "data_type": {"type": "string"},
        "nodata": {"type": ["number", "string", "null"]},
        "scale": {"type": "number"},
        "offset": {"type": "number"},
        "pixel_size": {
            "type": "object",
            "required": ["x", "y"],
            "properties": {
                "x": {"type": "number", "exclusiveMinimum": 0},
                "y": {"type": "number", "exclusiveMinimum": 0},
            },
            "additionalProperties": True,
        },
        "pixel_is_point": {"type": "boolean"},
        "transform": {
            "type": "array", "minItems": 6, "maxItems": 6,
            "items": {"type": "number"},
        },        # affine [a,b,c,d,e,f] — c,f = top-left corner (x,y)
        "overviews": {"type": "array", "items": {"type": "integer"}},
        "acquired_at": {"type": "string"},      # observation datetime
        "valid_time": {
            "type": ["object", "null"],
            "properties": {
                "start": {"type": "string"},
                "end": {"type": "string"},
            },
            "additionalProperties": True,
        },
        "processing": {
            "type": "object",
            "required": ["software", "version"],
            "properties": {
                "software": {"type": "string"},
                "version": {"type": "string"},
                "parameters": {"type": "object"},
            },
            "additionalProperties": True,
        },
        "source": {"type": "object", "additionalProperties": True},
        "quality": {"type": "object", "additionalProperties": True},
        "stac": {"type": "object", "additionalProperties": True},
    },
    "additionalProperties": True,
}


class RasterMetadataError(Exception):
    pass


# Serving-config contract (validated at tileset registration AND at
# render time). Colormaps are a closed set — unknown names are a
# client error (422), never a silent fallback.
KNOWN_COLORMAPS = ("terrain", "gray", "ndvi")
# Ramps with a physical meaning use a FIXED value range so the same value gets
# the same colour in every tile; the others stretch per tile (2nd-98th pct).
FIXED_COLORMAP_RANGE = {"ndvi": (-0.2, 0.9)}
KNOWN_RESAMPLING = ("nearest", "bilinear", "cubic", "average",
                    "mode", "max", "min", "med", "q1", "q3")
KNOWN_TILE_FORMATS = ("png", "webp", "terrarium")


def validate_raster_metadata(meta: dict) -> dict:
    """Validate a raster metadata document; returns it unchanged.
    Raises RasterMetadataError with jsonschema's error detail."""
    import jsonschema
    try:
        jsonschema.validate(meta, RASTER_METADATA_SCHEMA)
    except jsonschema.ValidationError as exc:
        raise RasterMetadataError(
            f"raster metadata invalid: {exc.message} "
            f"(at {list(exc.absolute_path)})") from exc
    return meta


def software_versions() -> dict:
    """Processing-software identity recorded in metadata/lineage."""
    out = {}
    try:
        import rasterio
        out["rasterio"] = rasterio.__version__
        try:
            out["gdal"] = rasterio.__gdal_version__
        except Exception:  # noqa: S110 — optional version probe
            pass
    except ImportError:
        out["rasterio"] = None
    return out
