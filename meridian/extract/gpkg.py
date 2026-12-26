"""GeoPackage adapter (M3/GEO-0005).

Reads .gpkg via stdlib sqlite3 — no geopandas/fiona dependency. Parses
GeoPackageBinary geometry blobs (magic 'GP', envelope flags, srs_id, WKB)
into shapely geometries, then GeoJSON payloads for the canonical
geometry boundary.

Layer handling: `layers` kwarg selects feature tables by name; default
(None) extracts ALL geometry tables and tags records with
`__layer__` attribute + per-layer record_locator. Never silently picks
an arbitrary layer — callers wanting one layer must name it.
"""
from __future__ import annotations

import os
import sqlite3
import struct
from pathlib import Path

from .adapters import ExtractedRecord

ADAPTER_VERSION = "1.0"

# gpkg_spatial_ref_sys srs_id -> CRS label (only well-known entries;
# anything else is passed through as 'EPSG:<id>' and left for the
# geometry boundary to resolve or quarantine)
_SRS_NAMES = {
    -1: "undefined", 0: "undefined",
    4326: "OGC:CRS84",       # GeoPackage stores lon/lat axis order per spec
    4979: "OGC:CRS84h",
}

# CRS labels that unambiguously mean lon/lat geographic coordinates.
# Anything else gets axis_order='unknown' — never guessed (r2-8).
_LONLAT_CRS_LABELS = {"OGC:CRS84", "CRS84", "OGC:CRS84h"}


def _gpkg_binary_to_wkb(blob: bytes) -> tuple[bytes, int | None]:
    """Parse GeoPackageBinary header, return (wkb, srs_id)."""
    if len(blob) < 8 or blob[:2] != b"GP":
        raise ValueError("not a GeoPackageBinary blob")
    blob[2]
    flags = blob[3]
    srs_id = struct.unpack("<I", blob[4:8])[0]
    # envelope code = flags & 0x07 -> 0 none,1 xy,2 xyz,3 xym,4 xyzm
    env_code = flags & 0x07
    env_len = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env_code]
    # header is 8 bytes magic/ver/flags/srs + envelope; WKB starts after
    wkb_start = 8 + env_len
    return blob[wkb_start:], (None if srs_id == 0 else srs_id)


def _qident(name: str) -> str:
    """Double-quote a SQLite identifier, escaping embedded quotes.

    Table/column names come from the GeoPackage file's own schema, so they
    are untrusted input to the SQL text."""
    return '"' + name.replace('"', '""') + '"'


def _srs_label(srs_id: int | None, conn: sqlite3.Connection | None,
               table: str | None = None) -> str | None:
    if srs_id is None:
        return None
    if srs_id in _SRS_NAMES:
        return _SRS_NAMES[srs_id]
    if conn is not None:
        try:
            row = conn.execute(
                "SELECT srs_name FROM gpkg_spatial_ref_sys WHERE srs_id=?",
                (srs_id,)).fetchone()
            if row and row[0]:
                return row[0]
        except sqlite3.Error:
            pass
    return f"EPSG:{srs_id}"


def _geom_columns(conn: sqlite3.Connection) -> dict[str, dict]:
    """table_name -> {column_name, srs_id, geometry_type_name}"""
    out: dict[str, dict] = {}
    try:
        rows = conn.execute(
            "SELECT table_name, column_name, srs_id, geometry_type_name"
            " FROM gpkg_geometry_columns").fetchall()
    except sqlite3.Error:
        return out
    for t, col, srs, gt in rows:
        out[t] = {"column": col, "srs_id": srs, "geom_type": gt}
    return out


def _contents(conn: sqlite3.Connection) -> dict[str, dict]:
    out: dict[str, dict] = {}
    try:
        rows = conn.execute(
            "SELECT table_name, data_type, identifier, description"
            " FROM gpkg_contents").fetchall()
    except sqlite3.Error:
        return out
    for t, dt, ident, desc in rows:
        out[t] = {"data_type": dt, "identifier": ident, "description": desc}
    return out


def extract_gpkg(data: bytes, *, layers: list[str] | None = None,
                 id_column: str | None = None) -> tuple[list[ExtractedRecord], list[str]]:
    """Extract all (or named) geometry layers from a GeoPackage.

    Returns records tagged with __layer__. FID is the default native id;
    id_column overrides. Missing/NULL geometry rows are kept with a
    warning (attributes still staged).
    """
    warnings: list[str] = []
    import tempfile
    fd, tmpname = tempfile.mkstemp(suffix=".gpkg")
    try:
        with os.fdopen(fd, "wb") as tf:
            tf.write(data)
        conn = sqlite3.connect(tmpname)
    except Exception:
        Path(tmpname).unlink(missing_ok=True)
        raise
    try:
        geom_cols = _geom_columns(conn)
        contents = _contents(conn)
        if not geom_cols:
            raise ValueError("not a GeoPackage: no gpkg_geometry_columns")
        tables = [t for t in geom_cols if t in contents
                  and contents[t]["data_type"] in ("features", "attributes")]
        if layers:
            missing = [layer for layer in layers if layer not in tables]
            if missing:
                raise ValueError(
                    f"gpkg layers not found: {missing}; available: {sorted(tables)}")
            tables = [t for t in tables if t in set(layers)]
        elif len(tables) > 1:
            warnings.append(
                f"multiple geometry layers {sorted(tables)} — extracting all; "
                "pass layers=[...] to select")
        records: list[ExtractedRecord] = []
        for table in sorted(tables):
            gc = geom_cols[table]
            col = gc["column"]
            cols = [r[1] for r in conn.execute(
                f"PRAGMA table_info({_qident(table)})")]
            has_fid = "fid" in cols
            srs_label = _srs_label(gc["srs_id"], conn, table)
            select_cols = ", ".join(_qident(c) for c in cols)
            rows = conn.execute(
                f"SELECT rowid AS __rid, {select_cols} FROM {_qident(table)}")  # nosec B608  # noqa: S608 — identifiers quote-escaped via _qident
            colnames = [d[0] for d in rows.description]
            for i, row in enumerate(rows):
                rec = dict(zip(colnames, row, strict=False))
                geom_blob = rec.pop(col, None)
                attrs = {k: _jsonable(v) for k, v in rec.items()
                         if k not in ("__rid",) and v is not None}
                native = None
                if id_column and attrs.get(id_column) is not None:
                    native = str(attrs[id_column])
                elif has_fid and rec.get("fid") is not None:
                    native = f"{table}:{rec['fid']}"
                else:
                    native = f"{table}:__row_{i}"
                    warnings.append(
                        f"{table} row {i}: no fid/id; positional fallback")
                geometry = None
                if geom_blob:
                    try:
                        wkb, blob_srs = _gpkg_binary_to_wkb(bytes(geom_blob))
                        from shapely import wkb as _wkb
                        from shapely.geometry import mapping
                        shp = _wkb.loads(wkb)
                        # blob srs_id is authoritative per-geometry; the
                        # table-level srs is only a default (GEO-0005 r2-8)
                        blob_label = _srs_label(blob_srs, conn)
                        eff_label = srs_label
                        if blob_label and srs_label and blob_label != srs_label:
                            warnings.append(
                                f"{table} row {i}: blob srs {blob_label} "
                                f"differs from table srs {srs_label}; "
                                "using blob")
                        if blob_label:
                            eff_label = blob_label
                        geometry = {
                            "payload": mapping(shp),
                            "payload_format": "geojson",
                            "source_crs": eff_label,
                            # lon/lat only for known geographic CRS;
                            # anything else is 'unknown', never guessed
                            "axis_order": ("lon_lat" if eff_label in
                                           _LONLAT_CRS_LABELS else "unknown"),
                            "height_type": "unknown",
                        }
                    except Exception as exc:  # noqa: BLE001
                        warnings.append(
                            f"{table} row {i}: geometry parse failed: {exc}")
                else:
                    warnings.append(f"{table} row {i}: NULL geometry")
                attrs["__layer__"] = table
                records.append(ExtractedRecord(
                    source_native_id=native, attributes=attrs,
                    geometry=geometry,
                    record_locator=f"{table}[{i}]"))
        return records, warnings
    finally:
        conn.close()
        # Windows can hold the file briefly after close — retry unlink.
        for _ in range(10):
            try:
                Path(tmpname).unlink()
                break
            except OSError:
                import time
                time.sleep(0.05)


def _jsonable(v):
    import datetime
    import uuid
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return v.hex()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, float) and v != v:  # NaN
        return None
    return v
