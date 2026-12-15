"""Extraction adapters: geojson, csv. Versioned; deterministic output.

Each adapter yields dicts:
  source_native_id, attributes, geometry (GeometryInput kwargs or None),
  record_locator, warnings
"""
from __future__ import annotations

import csv
import importlib
import io
import json
from dataclasses import dataclass, field

from ..observability import get_logger, incr

_log = get_logger(__name__)

ADAPTER_VERSION = "1.0"
SCHEMA_MAP_VERSION = "1.0"


@dataclass
class ExtractedRecord:
    source_native_id: str
    attributes: dict = field(default_factory=dict)
    geometry: dict | None = None      # kwargs for GeometryInput
    record_locator: str | None = None
    warnings: list[str] = field(default_factory=list)


def extract_geojson(data: bytes | str, id_keys: list[str] | None = None,
                    crs_default: str | None = None) -> tuple[list[ExtractedRecord], list[str]]:
    """Extract features from a GeoJSON FeatureCollection / Feature / geometry.

    id_keys: attribute names tried in order for source_native_id; falls back
    to feature index. Never fabricates IDs — index fallback is labelled.
    """
    warnings: list[str] = []
    text = data.decode("utf-8") if isinstance(data, bytes) else data
    doc = json.loads(text)
    if doc.get("type") == "FeatureCollection":
        features = doc.get("features", [])
    elif doc.get("type") == "Feature":
        features = [doc]
    else:
        features = [{"type": "Feature", "geometry": doc.get("geometry", doc),
                     "properties": doc.get("properties", {})}]

    # CRS: GeoJSON spec says WGS84 lon/lat (CRS84); older spec allowed crs member
    doc_crs = doc.get("crs", {}).get("properties", {}).get("name") if isinstance(doc.get("crs"), dict) else None
    crs = doc_crs or crs_default or "OGC:CRS84"
    records = []
    for i, feat in enumerate(features):
        props = dict(feat.get("properties") or {})
        native = None
        for k in (id_keys or ["id", "@id", "fid", "osm_id", "geonameid"]):
            if props.get(k) is not None:
                native = str(props[k])
                break
        if native is None and feat.get("id") is not None:
            native = str(feat["id"])
        if native is None:
            native = f"__index_{i}"
            warnings.append(f"feature {i}: no source id; using positional fallback")
        geom = feat.get("geometry")
        records.append(ExtractedRecord(
            source_native_id=native,
            attributes=props,
            geometry={
                "payload": geom, "payload_format": "geojson",
                "source_crs": crs, "axis_order": "lon_lat",
                "height_type": "unknown",
            } if geom else None,
            record_locator=f"features[{i}]",
        ))
    return records, warnings


def extract_csv(data: bytes | str, *, lon_column: str, lat_column: str,
                id_column: str | None = None,
                delimiter: str = ",",
                skip_zero_coords: bool = False,
                crs: str = "OGC:CRS84",
                extra_columns: list[str] | None = None) -> tuple[list[ExtractedRecord], list[str]]:
    """Extract point features from CSV with explicit coordinate columns.

    No coordinate guessing — columns are mandatory config. Rows missing
    coordinates or with unparseable values are skipped with warnings.
    """
    warnings: list[str] = []
    raw = data
    # zipped tabular dumps (e.g. GNIS DomesticNames_*_Text.zip): open the
    # largest .txt/.csv member rather than failing on binary zip bytes
    if isinstance(raw, (bytes, bytearray)) and raw[:2] == b"PK":
        import zipfile
        zf = zipfile.ZipFile(io.BytesIO(bytes(raw)))
        members = [n for n in zf.namelist()
                   if n.lower().endswith((".txt", ".csv"))]
        if not members:
            raise ValueError("zip contains no .txt/.csv member")
        name = max(members, key=lambda n: zf.getinfo(n).file_size)
        raw = zf.read(name)
    text = raw.decode("utf-8-sig") if isinstance(raw, (bytes, bytearray)) \
        else raw
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if reader.fieldnames is None or lon_column not in reader.fieldnames \
            or lat_column not in reader.fieldnames:
        raise ValueError(
            f"csv adapter requires header with columns {lon_column!r} and "
            f"{lat_column!r}; got {reader.fieldnames}")
    records = []
    for i, row in enumerate(reader):
        lon_s, lat_s = (row.get(lon_column) or "").strip(), (row.get(lat_column) or "").strip()
        if not lon_s or not lat_s:
            warnings.append(f"row {i}: missing coordinates; skipped")
            continue
        try:
            lon, lat = float(lon_s), float(lat_s)
        except ValueError:
            warnings.append(f"row {i}: non-numeric coordinates; skipped")
            continue
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            warnings.append(f"row {i}: coordinates outside WGS84 range; skipped")
            continue
        if skip_zero_coords and lon == 0.0 and lat == 0.0:
            warnings.append(f"row {i}: null-island coordinates; skipped")
            continue
        native = str(row.get(id_column)) if id_column and row.get(id_column) else f"__row_{i}"
        attrs = {k: v for k, v in row.items()
                 if k not in (lon_column, lat_column) and v not in (None, "")}
        records.append(ExtractedRecord(
            source_native_id=native,
            attributes=attrs,
            geometry={
                "payload": {"type": "Point", "coordinates": [lon, lat]},
                "payload_format": "geojson",
                "source_crs": crs, "axis_order": "lon_lat",
                "height_type": "unknown",
            },
            record_locator=f"row[{i}]",
        ))
    return records, warnings


ADAPTERS = {
    "geojson": {"version": ADAPTER_VERSION, "fn": extract_geojson},
    "csv": {"version": ADAPTER_VERSION, "fn": extract_csv},
}

# Populated when an extended adapter fails import (optional dep or bug).
ADAPTER_IMPORT_ERRORS: dict[str, str] = {}

_EXTENDED_ADAPTER_MODULES = ("gpkg", "geoparquet", "shapefile", "geonames")


def _register_extended_adapter(name: str) -> None:
    """Register one M3 adapter; record failures instead of swallowing them."""
    try:
        mod = importlib.import_module(f".{name}", package=__package__)
        ADAPTERS[name] = {"version": mod.ADAPTER_VERSION}
    except ImportError as exc:
        ADAPTER_IMPORT_ERRORS[name] = str(exc)
        _log.info("optional extract adapter %r not loaded: %s", name, exc)
    except Exception as exc:
        ADAPTER_IMPORT_ERRORS[name] = f"{type(exc).__name__}: {exc}"
        incr("extract.adapter_import_failed")
        _log.warning(
            "extract adapter %r failed to import; geojson/csv remain available",
            name,
            exc_info=True,
        )


def _register_extended() -> None:
    """Register M3 adapters so missing optional deps don't break geojson/csv."""
    for name in _EXTENDED_ADAPTER_MODULES:
        if name in ADAPTERS:
            continue
        _register_extended_adapter(name)


_register_extended()
