"""Opening view and main extent of a tileset, derived from its archive index.

The recorded extent of a tileset includes every tile, so one misplaced
source record can stretch it across an ocean. The opening view weights
each tile by its stored size and keeps the 5th to 95th percentile, which
follows where the data actually is. Nothing is decoded and nothing is
dropped from the tileset.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Iterator

# The view should fit about this many 256 px tiles across and down.
_FIT_X, _FIT_Y = 3.0, 2.0


def tile_sizes(get_bytes: Callable[[int, int], bytes]
               ) -> Iterator[tuple[int, int, int, int]]:
    """``(z, x, y, stored bytes)`` for each tile, from the directories only."""
    from pmtiles.tile import (deserialize_directory, deserialize_header,
                              tileid_to_zxy)
    header = deserialize_header(get_bytes(0, 127))
    pending = [(header["root_offset"], header["root_length"])]
    while pending:
        offset, length = pending.pop()
        for entry in deserialize_directory(get_bytes(offset, length)):
            if entry.run_length == 0:
                pending.append((header["leaf_directory_offset"]
                                + entry.offset, entry.length))
                continue
            for i in range(entry.run_length):
                z, x, y = tileid_to_zxy(entry.tile_id + i)
                yield z, x, y, entry.length


def _body(weighted: dict[int, int]) -> tuple[int, int]:
    """Weighted 5th and 95th percentile keys."""
    total = sum(weighted.values())
    keys = sorted(weighted)
    ends = []
    for order in (keys, keys[::-1]):
        seen = 0
        for key in order:
            seen += weighted[key]
            if seen >= total * 0.05:
                break
        ends.append(key)
    return ends[0], ends[1]


def _lonlat(x: float, y: float, n: int) -> tuple[float, float]:
    """Corner of tile column ``x``, row ``y`` in a grid ``n`` tiles wide."""
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return round((x / n) % 1.0 * 360 - 180, 5), round(lat, 5)


def data_view(tiles: Iterable[tuple[int, int, int, int]]
              ) -> tuple[list[float], list[float]] | None:
    """``(center, extent)`` for WebMercator tiles, or None without tiles.

    ``center`` is the TileJSON ``[lon, lat, zoom]``. ``extent`` is
    ``[west, south, east, north]`` of the tiles between the 5th and 95th
    percentile on each axis; west is greater than east when it crosses
    the antimeridian.
    """
    by_zoom: dict[int, list[tuple[int, int, int]]] = {}
    for z, x, y, size in tiles:
        by_zoom.setdefault(z, []).append((x, y, size))
    if not by_zoom:
        return None
    top = max(by_zoom)
    n = 2 ** top
    finest = by_zoom[top]
    rows: dict[int, int] = {}
    for _, y, size in finest:
        rows[y] = rows.get(y, 0) + max(size, 1)
    y0, y1 = _body(rows)
    # Columns are also measured from the heaviest tile. That span is only
    # narrower when the data sits on both sides of the antimeridian.
    heaviest = max(finest, key=lambda t: (t[2], -t[0], -t[1]))[0]
    spans = []
    for ref in (n // 2, heaviest):
        cols: dict[int, int] = {}
        for x, _, size in finest:
            dx = (x - ref + n // 2) % n - n // 2
            cols[dx] = cols.get(dx, 0) + max(size, 1)
        lo, hi = _body(cols)
        spans.append((ref + lo, ref + hi))
    x0, x1 = min(spans, key=lambda s: s[1] - s[0])
    zoom = math.floor(min(math.log2(_FIT_X * n / (x1 - x0 + 1)),
                          math.log2(_FIT_Y * n / (y1 - y0 + 1))))
    center = [*_lonlat((x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2, n),
              max(min(by_zoom), min(top, zoom))]
    west, north = _lonlat(x0, y0, n)
    east, south = _lonlat(x1 + 1, y1 + 1, n)
    if x1 + 1 - x0 >= n:
        west, east = -180.0, 180.0
    elif east == -180.0:
        east = 180.0
    return center, [west, south, east, north]
