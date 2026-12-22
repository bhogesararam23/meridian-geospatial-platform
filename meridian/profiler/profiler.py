"""Content-aware file profiler: detects geospatial/container formats by magic
bytes and structure — never trusts extensions. Safe on malformed input.

Produces a versioned profile report:
    {profile_version, format, family, confidence, size_bytes,
     detection, details, warnings}
"""
from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

PROFILE_VERSION = "1.0"
HEAD = 4096          # bytes sniffed for text formats
TAIL = 64            # parquet footer magic check


def _sniff(path: Path) -> dict:
    size = path.stat().st_size
    with open(path, "rb") as f:
        head = f.read(HEAD)
        if size > TAIL:
            f.seek(-TAIL, 2)
            tail = f.read(TAIL)
        else:
            tail = head
    return {"size": size, "head": head, "tail": tail}


def _looks_text(head: bytes) -> bool:
    sample = head[:512]
    if not sample:
        return False
    bad = sum(1 for b in sample if b < 9 or (13 < b < 32) or b == 127)
    return bad / len(sample) < 0.01


def detect(path: str | Path) -> dict:
    """Return a profile report for the file at `path`."""
    from typing import Any
    p = Path(path)
    rep: dict[str, Any] = {"profile_version": PROFILE_VERSION, "path": str(p),
                           "format": "unknown", "family": "unknown",
                           "confidence": "none", "detection": "magic_bytes",
                           "details": {}, "warnings": []}
    try:
        info = _sniff(p)
    except OSError as e:
        rep["warnings"].append(f"unreadable: {e}")
        return rep
    rep["size_bytes"] = info["size"]
    h, t = info["head"], info["tail"]
    if not h:
        rep["warnings"].append("empty file")
        return rep

    # --- binary magics ---
    if h[:4] == b"PK\x03\x04" or h[:4] == b"PK\x05\x06" or h[:4] == b"PK\x07\x08":
        return _zip_family(p, rep)
    if h[:4] in (b"II*\x00", b"MM\x00*"):
        rep.update(format="tiff", family="raster", confidence="high",
                   details={"byte_order": "little" if h[:2] == b"II" else "big",
                            "magic": "TIFF header"})
        # GeoTIFF keys need deeper parse; flag likely-geospatial by extension-free note
        rep["warnings"].append("TIFF; GeoTIFF tag inspection not performed")
        return rep
    if h[:4] == b"PAR1" and t.rstrip(b"\x00").endswith(b"PAR1"):
        rep.update(format="parquet", family="columnar", confidence="high",
                   details={"magic": "PAR1 header+footer"})
        return rep
    if h[:2] == b"\x1f\x8b":
        rep.update(format="gzip", family="compression", confidence="high",
                   details={"magic": "gzip"})
        rep["warnings"].append("compressed container; inner format not inspected")
        return rep
    if h[:5] == b"%PDF-":
        rep.update(format="pdf", family="document", confidence="high")
        return rep
    if h[:8] == b"\x89PNG\r\n\x1a\n":
        rep.update(format="png", family="raster_image", confidence="high")
        return rep
    if h[:3] == b"\xff\xd8\xff":
        rep.update(format="jpeg", family="raster_image", confidence="high")
        return rep
    if h[:8] == b"\x89HDF\r\n\x1a\n":
        rep.update(format="hdf5", family="container", confidence="high")
        return rep
    if h[:4] == b"CDF\x01" or h[:4] == b"CDF\x02" or \
            (len(h) > 512 and h[512:516] in (b"CDF\x01", b"CDF\x02")):
        rep.update(format="netcdf", family="raster", confidence="high")
        return rep
    if h[:16] == b"SQLite format 3\x00":
        rep.update(format="sqlite", family="database", confidence="high",
                   details={"magic": "SQLite header"})
        rep["warnings"].append("SQLite container (mbtiles/geopackage-sidecar possible)")
        return rep
    if len(h) >= 100 and struct.unpack(">i", h[:4])[0] == 9994:
        # validate the rest of the 100-byte header before claiming shapefile
        file_len = struct.unpack(">i", h[24:28])[0]
        version = struct.unpack(">i", h[28:32])[0]
        shape_type = struct.unpack("<i", h[32:36])[0]
        known_types = set(range(0, 32)) | {100}  # common ESRI shape types
        plausible = (version == 1000 and shape_type in known_types
                     and 100 <= file_len <= info["size"] + 100)
        rep.update(format="shapefile", family="vector",
                   confidence="high" if plausible else "medium",
                   details={"magic": "shapefile 9994",
                            "version": version, "shape_type": shape_type})
        if not plausible:
            rep["warnings"].append("shapefile magic but header fields implausible")
        rep["warnings"].append(".shx/.dbf sidecars not inspected")
        return rep
    if h[:4] == b"OSM " or b"OSMHeader" in h[:64] or b"OSMData" in h[:64]:
        # OSM PBF BlobHeader: field1 string 'OSMHeader'/'OSMData' near offset 1
        rep.update(format="osm_pbf", family="vector", confidence="medium",
                   details={"magic": "OSM PBF blob header marker"})
        return rep

    # --- text formats ---
    # tolerate UTF-8 BOM and UTF-16 BOMs before text heuristics
    text_head = h
    if h.startswith(b"\xef\xbb\xbf"):
        text_head = h[3:]
    elif h.startswith(b"\xff\xfe") or h.startswith(b"\xfe\xff"):
        try:
            text_head = h.decode("utf-16", errors="replace").encode("utf-8")
        except Exception:
            text_head = h
    if _looks_text(text_head):
        head_text = text_head[:HEAD].decode("utf-8", errors="replace")
        stripped = head_text.lstrip()
        if stripped.startswith("{") or stripped.startswith("["):
            obj = None
            # only full-parse when the whole file fit in the sniff window
            if info["size"] <= HEAD:
                try:
                    obj = json.loads(head_text)
                except Exception:
                    obj = None
            if obj is None:
                # truncated/large JSON — classify by first-token heuristic
                if '"FeatureCollection"' in head_text[:2000] or '"Feature"' in head_text[:2000]:
                    rep.update(format="geojson", family="vector", confidence="medium",
                               details={"heuristic": "FeatureCollection token"})
                    if info["size"] > HEAD:
                        rep["warnings"].append("JSON >4KiB sniff window; classified by token heuristic")
                    return rep
                rep.update(format="json", family="structured", confidence="medium")
                return rep
            if isinstance(obj, dict) and obj.get("type") == "FeatureCollection":
                feats = obj.get("features")
                rep.update(format="geojson", family="vector", confidence="high",
                           details={"features": len(feats) if isinstance(feats, list) else "non-list"})
                return rep
            rep.update(format="json", family="structured", confidence="high")
            return rep
        if "<osm" in head_text[:2000] or ("<?xml" in head_text[:200] and "<osm" in head_text):
            rep.update(format="osm_xml", family="vector", confidence="high",
                       details={"heuristic": "<osm element"})
            return rep
        if "<?xml" in stripped[:200]:
            rep.update(format="xml", family="structured", confidence="medium")
            return rep
        first = head_text.splitlines()[0] if head_text.splitlines() else ""
        if "\t" in first:
            rep.update(format="tsv", family="tabular", confidence="medium",
                       details={"delimiter": "tab"})
            return rep
        if "," in first:
            rep.update(format="csv", family="tabular", confidence="medium",
                       details={"delimiter": "comma"})
            return rep
        rep.update(format="text", family="unstructured", confidence="low")
        return rep

    rep["warnings"].append("no format signature matched")
    return rep


def _zip_family(path: Path, rep: dict) -> dict:
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            # a real GeoPackage has gpkg_contents plus at least one gpkg_* table
            gpkg_tables = {n for n in names
                           if n.startswith("gpkg_") and "." not in n}
            if "gpkg_contents" in names and len(gpkg_tables) >= 2:
                rep.update(format="geopackage", family="vector+rasters", confidence="high",
                           details={"magic": "ZIP+gpkg_contents+gpkg_* tables"})
                return rep
            doc_props = any(n.startswith("docProps/") for n in names)
            xl = "xl/workbook.xml" in names
            if xl:
                rep.update(format="xlsx", family="office", confidence="high")
                return rep
            if doc_props:
                rep.update(format="office_open_xml", family="office", confidence="medium")
                return rep
            rep.update(format="zip", family="container", confidence="medium",
                       details={"entries": len(names)})
            rep["warnings"].append("generic ZIP container; contents not geospatial-verified")
            return rep
    except zipfile.BadZipFile:
        rep.update(format="zip_truncated", family="container", confidence="low",
                   warnings=["ZIP magic but archive unreadable/corrupt"])
        return rep


def profile_file(path: str | Path) -> dict:
    """Public API: detect + report. Never raises on malformed input."""
    try:
        return detect(path)
    except Exception as e:  # last-resort guard — profiler must never crash pipeline
        return {"profile_version": PROFILE_VERSION, "path": str(path),
                "format": "unknown", "family": "unknown", "confidence": "none",
                "detection": "error", "details": {},
                "warnings": [f"profiler error: {e}"]}
