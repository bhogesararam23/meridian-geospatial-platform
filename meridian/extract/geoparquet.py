"""GeoParquet adapter (M3/GEO-0005).

Reads Parquet files with a 'geo' schema-metadata member (GeoParquet
spec). Only metadata versions actually exercised by tests are claimed:
we accept any 'geo' version but record it in warnings; WKB encoding is
required (other encodings → per-record warning + skip).

CRS comes from the geo metadata (PROJJSON or authority string) — never
guessed. Native id: optional id_column kwarg, else deterministic
row-index fallback labelled in warnings.
"""
from __future__ import annotations

import io
import json

from .adapters import ExtractedRecord

ADAPTER_VERSION = "1.0"
GEO_METADATA_VERSIONS_TESTED = {"0.4.0", "1.0.0", "1.1.0"}


def _read_geo_metadata(schema) -> dict | None:
    md = schema.metadata or {}
    raw = md.get(b"geo")
    if raw is None:
        return None
    return json.loads(raw.decode("utf-8"))


def _crs_label(col_meta: dict) -> str | None:
    crs = col_meta.get("crs")
    if crs is None:
        # GeoParquet spec: absent crs means OGC:CRS84 (lon/lat)
        return "OGC:CRS84"
    if isinstance(crs, str):
        return crs
    if isinstance(crs, dict):
        # PROJJSON: prefer id.authority+code, else name
        ids = crs.get("id") or {}
        if ids.get("authority") and ids.get("code") is not None:
            return f"{ids['authority']}:{ids['code']}"
        return crs.get("name")
    return None


# CRS labels that unambiguously mean lon/lat. "EPSG:4326" is deliberately
# NOT here: official axis order is lat/lon and PROJJSON/WKT producers vary
# — axis_order='unknown' lets the geometry boundary quarantine rather than
# silently accept possibly-swapped coordinates (r2-9).
_LONLAT_CRS_LABELS = {"OGC:CRS84", "CRS84", "urn:ogc:def:crs:OGC:1.3:CRS84"}


def extract_geoparquet(data: bytes, *, id_column: str | None = None,
                       batch_size: int = 8192
                       ) -> tuple[list[ExtractedRecord], list[str]]:
    """Extract features from a GeoParquet file (bytes)."""
    import pyarrow.parquet as pq
    from shapely import wkb as _wkb
    from shapely.geometry import mapping

    warnings: list[str] = []
    pf = pq.ParquetFile(io.BytesIO(data))
    geo = _read_geo_metadata(pf.schema_arrow)
    if geo is None:
        raise ValueError("not a GeoParquet file: missing 'geo' schema metadata")
    ver = str(geo.get("version", "?"))
    if ver not in GEO_METADATA_VERSIONS_TESTED:
        warnings.append(f"geo metadata version {ver} not in tested set "
                        f"{sorted(GEO_METADATA_VERSIONS_TESTED)} — proceeding "
                        "with caution")
    primary = geo.get("primary_column", "geometry")
    col_meta = (geo.get("columns") or {}).get(primary) or {}
    encoding = col_meta.get("encoding", "WKB")
    crs_label = _crs_label(col_meta)
    axis_label = ("lon_lat" if crs_label in _LONLAT_CRS_LABELS
                  else "unknown")
    geom_types = col_meta.get("geometry_types") or []

    schema_names = pf.schema_arrow.names
    if primary not in schema_names:
        raise ValueError(f"primary geometry column {primary!r} not in schema")
    attr_names = [n for n in schema_names if n != primary]

    records: list[ExtractedRecord] = []
    row_idx = 0
    for batch in pf.iter_batches(batch_size=batch_size):
        n = batch.num_rows
        geoms = batch.column(primary).to_pylist()
        cols = {name: batch.column(name).to_pylist() for name in attr_names}
        for i in range(n):
            native = None
            if id_column and id_column in cols and cols[id_column][i] is not None:
                native = str(cols[id_column][i])
            if native is None:
                native = f"__row_{row_idx}"
                warnings.append(
                    f"row {row_idx}: no source id; positional fallback")
            attrs = {k: _jsonable(v) for k, v in
                     ((name, cols[name][i]) for name in attr_names)
                     if v is not None}
            geometry = None
            blob = geoms[i]
            if blob is not None:
                try:
                    if encoding != "WKB":
                        raise ValueError(f"unsupported encoding {encoding!r}")
                    shp = _wkb.loads(bytes(blob))
                    geometry = {
                        "payload": mapping(shp),
                        "payload_format": "geojson",
                        "source_crs": crs_label,
                        "axis_order": axis_label,
                        "height_type": "unknown",
                    }
                except Exception as exc:  # noqa: BLE001
                    warnings.append(
                        f"row {row_idx}: geometry decode failed: {exc}")
            else:
                warnings.append(f"row {row_idx}: NULL geometry")
            records.append(ExtractedRecord(
                source_native_id=native, attributes=attrs, geometry=geometry,
                record_locator=f"row[{row_idx}]"))
            row_idx += 1
    if geom_types:
        warnings.append(f"declared geometry_types: {geom_types}")
    return records, warnings


def _jsonable(v):
    import datetime
    import uuid
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return v.hex()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, float) and v != v:
        return None
    return v
