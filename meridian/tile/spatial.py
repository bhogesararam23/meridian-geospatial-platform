"""Spatial read units for tile builds (GEO-0011 / M9-E).

This is a *processing* layout for the tile pipeline, not a canonical
table partition and not a decision of ADR-0005 (H3 vs S2). Web Mercator
tiles are already a quadtree, so a feature's parent cell at a fixed
index zoom is the same math the encoder uses to address tiles.

Bins are newline-delimited GeoJSON, one release feature per line, written
once and read by the partitions that can emit that feature. A feature
whose projected bbox meets several cells is copied into each of those
bins; each partition then emits only the tiles it owns, so boundary
features are not published twice.

Zooms coarser than the index zoom have no smaller owner than the zoom
itself. Those partitions stream every bin (the features that exist) one
feature at a time. They do not parse a FeatureCollection DOM.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from collections.abc import Iterator

INDEX_ZOOM = 3
SPATIAL_SCHEME = "webmerc-parent-z3-v1"
# One feature larger than this is rejected rather than buffered unbounded.
MAX_FEATURE_BYTES = 32 * 1024 * 1024


class SpatialIndexError(Exception):
    pass


def owned_tile_range(z: int, cell: list | tuple | None,
                     index_zoom: int = INDEX_ZOOM):
    """Inclusive tile range owned by a parent cell at ``z``.

    ``None`` means the partition owns every tile at this zoom (coarse
    zooms, and non-webmerc matrices).
    """
    if cell is None or z < index_zoom:
        return None
    cx, cy = int(cell[0]), int(cell[1])
    shift = z - index_zoom
    size = 1 << shift
    x0 = cx * size
    y0 = cy * size
    return (x0, y0, x0 + size - 1, y0 + size - 1)


def intersect_ranges(a, b):
    if a is None:
        return b
    if b is None:
        return a
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    if x0 > x1 or y0 > y1:
        return None
    return (x0, y0, x1, y1)


def iter_geojson_features(raw) -> Iterator[dict]:
    """Yield features from a Meridian release FeatureCollection.

    ``raw`` is a binary file object. The full document is never passed to
    ``json.loads``; each feature is decoded and then discarded by the
    caller. A single feature larger than ``MAX_FEATURE_BYTES`` fails.
    """
    decoder = json.JSONDecoder()
    import codecs
    text_dec = codecs.getincrementaldecoder("utf-8")()
    buf = ""
    found = False
    eof = False
    while not eof:
        chunk = raw.read(65536)
        if not chunk:
            eof = True
            buf += text_dec.decode(b"", final=True)
        else:
            buf += text_dec.decode(chunk)
        if not found:
            idx = buf.find('"features"')
            if idx < 0:
                if eof or len(buf) > 1_000_000:
                    raise SpatialIndexError(
                        "release GeoJSON has no features array in the "
                        "header (expected a FeatureCollection)")
                continue
            br = buf.find("[", idx)
            if br < 0:
                if eof:
                    raise SpatialIndexError("features array was not opened")
                continue
            buf = buf[br + 1:]
            found = True
        while True:
            buf = buf.lstrip(" \t\r\n")
            if not buf:
                break
            if buf[0] == "]":
                return
            if buf[0] == ",":
                buf = buf[1:]
                continue
            try:
                obj, end = decoder.raw_decode(buf)
            except json.JSONDecodeError:
                if eof:
                    raise SpatialIndexError(
                        "truncated feature in release GeoJSON") from None
                break
            if not isinstance(obj, dict):
                raise SpatialIndexError("feature is not a JSON object")
            yield obj
            buf = buf[end:]
            if len(buf) > MAX_FEATURE_BYTES:
                raise SpatialIndexError(
                    f"feature exceeds {MAX_FEATURE_BYTES} bytes")
        if len(buf) > MAX_FEATURE_BYTES:
            raise SpatialIndexError(
                f"feature exceeds {MAX_FEATURE_BYTES} bytes")


def _cells_for_matrix(feat: dict, matrix, index_zoom: int):
    """Parent cells this feature must be readable from.

    Uses ``prepare_feature`` so the cell is the same quadtree the encoder
    walks. Returns a list of ``(cx, cy)`` for webmerc, or ``[None]`` when
    the feature belongs to a polar matrix (one bin per matrix).
    """
    from .geom import prepare_feature
    pf = prepare_feature(feat, matrix)
    if pf is None:
        return []
    if pf.excluded or pf.geom_proj is None:
        return ["excluded"]
    if matrix.matrix_id != "webmerc":
        return [None]
    # Per-part bounds, not the union. An antimeridian split is two parts
    # near ±180; the union bbox is the whole world and would copy the
    # feature into every cell.
    cells = set()
    for part in _parts(pf.geom_proj):
        x0, y0, x1, y1 = matrix.tile_range_for_bbox(index_zoom, part.bounds)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                cells.add((x, y))
    return list(cells)


def _parts(geom):
    if geom.geom_type == "GeometryCollection" or geom.geom_type.startswith("Multi"):
        for child in geom.geoms:
            yield from _parts(child)
    else:
        yield geom


def index_features(features: Iterator[dict], store, matrix_ids: list[str],
                   index_zoom: int = INDEX_ZOOM) -> dict:
    """Stream features into per-cell NDJSON bins. Returns bin descriptors.

    Memory is one feature plus the open cell files, not the parsed
    FeatureCollection. Callers verify the source checksum before iterating.
    """
    from .matrix import MATRICES
    tmp = tempfile.mkdtemp(prefix="mr-tilebins-")
    handles: dict[str, tuple] = {}
    counts: dict[str, int] = {}
    seen = 0
    excluded = 0
    try:
        for feat in features:
            seen += 1
            line = json.dumps(feat, sort_keys=True,
                              separators=(",", ":"),
                              ensure_ascii=False) + "\n"
            for mid in matrix_ids:
                matrix = MATRICES[mid]
                cells = _cells_for_matrix(feat, matrix, index_zoom)
                if cells == ["excluded"]:
                    excluded += 1
                    continue
                for cell in cells:
                    if cell is None:
                        key = f"{mid}:*"
                    else:
                        key = f"{mid}:{cell[0]}:{cell[1]}"
                    slot = handles.get(key)
                    if slot is None:
                        path = os.path.join(
                            tmp, key.replace(":", "_") + ".ndjson")
                        fh = open(path, "w", encoding="utf-8", newline="\n")
                        slot = (path, fh)
                        handles[key] = slot
                        counts[key] = 0
                    slot[1].write(line)
                    counts[key] += 1
        bins = {}
        for key, (path, fh) in handles.items():
            fh.close()
            ref = store.put_file(
                "tilebins", path, ext="ndjson",
                content_type="application/x-ndjson")
            bins[key] = {"locator": str(ref), "sha256": ref.sha256,
                         "features": counts[key]}
        return {"bins": bins, "features_seen": seen,
                "excluded": excluded, "index_zoom": index_zoom,
                "scheme": SPATIAL_SCHEME}
    finally:
        for path, fh in handles.values():
            try:
                fh.close()
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)


def units_for(matrix_id: str, zooms: list[int], bins: dict,
              index_zoom: int = INDEX_ZOOM) -> list[dict]:
    """Partition units for one matrix.

    Web Mercator zooms below ``index_zoom`` are one unit per zoom that
    streams every bin. Zooms at or above the index are one unit per
    occupied parent cell, and that unit emits every requested fine zoom
    so the bin is the read unit. Polar matrices stay one unit per zoom
    over their single bin (ADR-0016).
    """
    zooms = sorted(set(int(z) for z in zooms))
    matrix_bins = []
    for key, info in bins.items():
        parts = key.split(":")
        if parts[0] != matrix_id:
            continue
        matrix_bins.append((key, info))
    if not matrix_bins:
        return []
    all_locs = [{"locator": info["locator"], "sha256": info["sha256"]}
                for _key, info in sorted(matrix_bins)]
    if matrix_id != "webmerc":
        return [{"zooms": [z], "cell": None, "bin_locators": all_locs}
                for z in zooms]
    low = [z for z in zooms if z < index_zoom]
    high = [z for z in zooms if z >= index_zoom]
    units = [{"zooms": [z], "cell": None, "bin_locators": list(all_locs)}
             for z in low]
    if high:
        cells = []
        for key, info in matrix_bins:
            _mid, cx, cy = key.split(":")
            cells.append((int(cx), int(cy), info))
        for cx, cy, info in sorted(cells):
            units.append({
                "zooms": list(high),
                "cell": [cx, cy],
                "bin_locators": [{"locator": info["locator"],
                                  "sha256": info["sha256"]}],
            })
    return units


def iter_bin_features(locators: list[dict]):
    """Yield features from verified NDJSON bins, one line at a time."""
    import hashlib
    from ..storage import _local_path, read_ref

    for spec in locators:
        loc = spec["locator"]
        expect = spec["sha256"]
        if loc.startswith("s3://"):
            data = read_ref(loc)
            if hashlib.sha256(data).hexdigest() != expect:
                raise SpatialIndexError(
                    f"tile bin checksum mismatch: {loc}")
            for line in data.decode("utf-8").splitlines():
                if line:
                    yield json.loads(line)
            continue
        path = _local_path(loc)
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for raw in fh:
                h.update(raw)
                line = raw.decode("utf-8").strip()
                if line:
                    yield json.loads(line)
        if h.hexdigest() != expect:
            raise SpatialIndexError(f"tile bin checksum mismatch: {loc}")
