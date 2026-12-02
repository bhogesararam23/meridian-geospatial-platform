"""Shapefile adapter (M3/GEO-0005).

Reads .shp(+ .shx/.dbf/.prj) via pyshp, or a .zip containing them.
Zip handling is defensive: path-traversal rejection, member-count and
uncompressed-size caps, no absolute paths.

CRS comes from the .prj WKT when present — passed through as
source_crs text (the geometry boundary resolves or quarantines it);
never guessed. Native id: optional attribute column via id_column,
else deterministic record-number fallback.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from .adapters import ExtractedRecord

ADAPTER_VERSION = "1.0"

MAX_ZIP_MEMBERS = 64
MAX_ZIP_UNCOMPRESSED = 512 * 1024 * 1024   # 512 MiB
MAX_MEMBER_NAME = 512


def _read_zip_safe(data: bytes) -> dict[str, bytes]:
    """Extract a shapefile set from zip bytes with traversal/size guards."""
    out: dict[str, bytes] = {}
    total = 0
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_MEMBERS:
            raise ValueError(f"zip has {len(infos)} members > {MAX_ZIP_MEMBERS}")
        for info in infos:
            name = info.filename
            if len(name) > MAX_MEMBER_NAME or name.startswith(("/", "\\")) \
                    or ".." in name.replace("\\", "/").split("/"):
                raise ValueError(f"unsafe zip member path: {name!r}")
            if info.file_size > MAX_ZIP_UNCOMPRESSED:
                raise ValueError(
                    f"zip member {name!r} uncompressed {info.file_size} > cap")
            total += info.file_size
            if total > MAX_ZIP_UNCOMPRESSED:
                raise ValueError("zip uncompressed total exceeds cap")
            out[Path(name).name.lower()] = zf.read(info)
    return out


def _find_shp_set(files: dict[str, bytes]) -> tuple[str, bytes, bytes | None,
                                                  bytes | None, bytes | None]:
    """Locate .shp/.shx/.dbf/.prj within a {lower_name: bytes} map."""
    shp = next((n for n in files if n.endswith(".shp")), None)
    if not shp:
        raise ValueError("no .shp member found")
    base = shp[:-4]
    shx = files.get(base + ".shx")
    dbf = files.get(base + ".dbf")
    prj = files.get(base + ".prj")
    return base, files[shp], shx, dbf, prj


# Well-known .prj WKT signatures -> EPSG labels. Only applied when the
# datum/spheroid text unambiguously identifies the CRS; anything else is
# passed through verbatim for the geometry boundary to resolve or
# quarantine. This is recognition, not guessing.
_KNOWN_PRJ = [
    ('GEOGCS["WGS 84"', "EPSG:4326"),
    ('GEOGCS["GCS_WGS_1984"', "EPSG:4326"),
    ('GEOGCS["WGS_1984"', "EPSG:4326"),
    ('PROJCS["OSGB36', "EPSG:27700"),
]


def _wkt_to_crs_label(wkt: str | None) -> str | None:
    if not wkt:
        return None
    wkt = wkt.strip()
    for sig, epsg in _KNOWN_PRJ:
        if sig in wkt:
            return epsg
    # keep it honest: pass the WKT through; the geometry boundary decides
    # whether it can resolve. Truncate absurdly long WKT.
    return wkt[:4000] if len(wkt) > 4000 else wkt


def extract_shapefile(data: bytes, *, id_column: int | str | None = None
                      ) -> tuple[list[ExtractedRecord], list[str]]:
    """Extract features from shapefile bytes (.shp file or .zip set)."""
    import shapefile as shp_mod
    from shapely.geometry import mapping, shape as shp_shape

    warnings: list[str] = []
    if data[:2] == b"PK":
        files = _read_zip_safe(data)
    else:
        files = {Path("in.shp").name.lower(): data}
        # bare .shp without sidecars: geometry only, no attributes
    base, shp_bytes, shx_bytes, dbf_bytes, prj_bytes = _find_shp_set(files)

    kwargs = {"shp": io.BytesIO(shp_bytes)}
    if shx_bytes:
        kwargs["shx"] = io.BytesIO(shx_bytes)
    if dbf_bytes:
        kwargs["dbf"] = io.BytesIO(dbf_bytes)
    reader = shp_mod.Reader(**kwargs)
    crs_label = _wkt_to_crs_label(
        prj_bytes.decode("utf-8", "replace") if prj_bytes else None)
    if crs_label is None:
        warnings.append("no .prj — CRS unknown (will be quarantined by "
                        "geometry boundary if canonical use requires it)")

    fields = [f[0] for f in (reader.fields[1:] if reader.fields else [])]
    # DBF text is NOT reliably utf-8 — real-world files are mostly cp1252.
    # Try strict utf-8 first; on decode failure restart as cp1252 with
    # replacement chars + warning rather than crashing the whole run
    # (review 2, finding 2). pyshp has no LDID handling.
    try:
        shape_records = list(reader.iterShapeRecords())
    except UnicodeDecodeError:
        warnings.append("DBF is not valid utf-8; re-read as cp1252 with "
                        "replacement characters")
        reader.close()
        kwargs_enc = dict(kwargs)
        kwargs_enc["encoding"] = "cp1252"
        kwargs_enc["encodingErrors"] = "replace"
        reader = shp_mod.Reader(**kwargs_enc)
        shape_records = list(reader.iterShapeRecords())
        fields = [f[0] for f in (reader.fields[1:] if reader.fields else [])]
    id_idx = None
    if id_column is not None:
        if isinstance(id_column, int):
            id_idx = id_column
        elif id_column in fields:
            id_idx = fields.index(id_column)
        else:
            warnings.append(f"id_column {id_column!r} not in dbf fields")

    records: list[ExtractedRecord] = []
    for i, sr in enumerate(shape_records):
        attrs = {}
        if sr.record:
            for j, fname in enumerate(fields):
                v = sr.record[j] if j < len(sr.record) else None
                if v not in (None, ""):
                    attrs[fname] = _jsonable(v)
        native = None
        if id_idx is not None and sr.record and id_idx < len(sr.record):
            native = str(sr.record[id_idx])
        if native is None:
            native = f"{base}__rec_{i}"
            warnings.append(f"record {i}: no source id; positional fallback")
        geometry = None
        try:
            geo = shp_shape(sr.shape.__geo_interface__)
            geometry = {
                "payload": mapping(geo),
                "payload_format": "geojson",
                "source_crs": crs_label,
                # shapefile coords are always (x, y); only claim lon/lat
                # when the CRS is geographic WGS84 — otherwise "unknown"
                # so the geometry boundary quarantines rather than guesses
                "axis_order": ("lon_lat" if crs_label == "EPSG:4326"
                               else "unknown"),
                "height_type": "unknown",
            }
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"record {i}: geometry conversion failed: {exc}")
        records.append(ExtractedRecord(
            source_native_id=native, attributes=attrs, geometry=geometry,
            record_locator=f"{base}[{i}]"))
    reader.close()
    return records, warnings


def _jsonable(v):
    import datetime
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    if isinstance(v, float) and v != v:
        return None
    return v
