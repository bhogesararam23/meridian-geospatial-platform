"""US Census TIGER/Line road-feature reader for routing (GEO-0008).

Reads the per-county `tl_YYYY_SCCCC_roads.zip` shapefile set and yields
routing features: {"parts": [[(lon,lat),...]], "attrs": {...}}.

Honest attribute mapping — TIGER/Line roads carry only LINEARID,
FULLNAME, RTTYP, MTFCC:

- road_class  <- MTFCC verbatim (S1100/S1200/S1400/S1500/S1630/…)
- name        <- FULLNAME (NULL when unnamed)
- oneway       <- 'unknown' ALWAYS: TIGER has no direction field.
                 The engine routes both directions under an explicit
                 exploratory assumption disclosed in route responses —
                 never asserted as verified two-way.
- access_*    <- 'unknown': no access attributes exist in the source.
- maxspeed    <- NULL: TIGER publishes no speed limits.
- licence_domain <- caller-supplied (dataset card: 'open').

CRS: TIGER/Line is NAD83 geographic (EPSG:4269). NAD83 and WGS84
differ by <= ~2 m in CONUS — below routing snap tolerance — so
coordinates are stored as CRS84 with the deviation recorded in stats.
No fabricated transform is applied.
"""
from __future__ import annotations

import io
import zipfile
from typing import Any

ADAPTER_VERSION = "tiger-roads/1.0"

def read_tiger_roads(zip_bytes: bytes, *, licence_domain: str = "open",
                     limit: int | None = None) -> tuple[list[dict], dict]:
    """Parse a TIGER roads zip -> (features, meta).

    meta: {records, multipart, degenerate, crs, fields_seen}.
    """
    import shapefile as shp_mod

    files: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            files[info.filename.lower()] = zf.read(info)
    shp_name = next(n for n in files if n.endswith(".shp"))
    base = shp_name[:-4]
    kwargs = {"shp": io.BytesIO(files[shp_name])}
    if base + ".shx" in files:
        kwargs["shx"] = io.BytesIO(files[base + ".shx"])
    if base + ".dbf" in files:
        kwargs["dbf"] = io.BytesIO(files[base + ".dbf"])
    reader = shp_mod.Reader(**kwargs)
    fields = [f[0] for f in (reader.fields[1:] if reader.fields else [])]

    features: list[dict] = []
    meta: dict[str, Any] = {"records": 0, "multipart": 0, "degenerate": 0,
            "crs": "EPSG:4269 (NAD83; <=2m from WGS84, unprojected)",
            "fields_seen": fields}
    for sr in reader.iterShapeRecords():
        meta["records"] += 1
        if limit and len(features) >= limit:
            break
        rec = dict(zip(fields, sr.record, strict=False)) if fields else {}
        shape = sr.shape
        parts = []
        if shape.shapeType in (shp_mod.POLYLINE, shp_mod.POLYLINEZ,
                               shp_mod.POLYLINEM):
            pts = [(p[0], p[1]) for p in shape.points]
            # pyshp arcs: parts indices split the point list
            idx = list(shape.parts) + [len(pts)]
            for a, b in zip(idx, idx[1:], strict=False):
                seg = pts[a:b]
                if len(seg) >= 2:
                    parts.append(seg)
            if len(parts) > 1:
                meta["multipart"] += 1
        else:
            meta["degenerate"] += 1
            continue
        if not parts:
            meta["degenerate"] += 1
            continue
        name = rec.get("FULLNAME") or None
        features.append({
            "parts": parts,
            "attrs": {
                "name": name,
                "road_class": rec.get("MTFCC") or "unknown",
                "road_kind": "road",
                "oneway": "unknown",      # data gap — see module docstring
                "access_vehicle": "unknown",
                "access_bicycle": "unknown",
                "access_foot": "unknown",
                "maxspeed_kmh": None,
                "surface": None,
                "toll": None,
                "source_feature_id": str(rec.get("LINEARID") or ""),
                "licence_domain": licence_domain,
            },
        })
    return features, meta
