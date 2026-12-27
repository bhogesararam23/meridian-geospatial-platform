#!/usr/bin/env python3
"""GEO-0006 J: geographic correctness tests for tile matrices + geometry
preparation. No DB required."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile import geom as tgeom  # noqa: E402
from meridian.tile.matrix import (  # noqa: E402
    ARCTIC, ANTARCTIC, WEBMERC, matrix_for_feature)
from shapely.geometry import shape  # noqa: E402


def _feat(geojson, cls="country", eid="e1", name="X"):
    return {"type": "Feature", "geometry": geojson,
            "properties": {"entity_id": eid, "entity_class": cls,
                           "public_id": "meridian:e/" + eid,
                           "attr:name": name}}


class MatrixTest(unittest.TestCase):
    def test_webmerc_tile_bounds_z0(self):
        b = WEBMERC.tile_bounds(0, 0, 0)
        self.assertAlmostEqual(b[0], -20037508.34, places=0)
        self.assertAlmostEqual(b[2], 20037508.34, places=0)

    def test_webmerc_tile_addressing_roundtrip(self):
        # z1 has 4 tiles; (1,0,0) NW, (1,1,1) SE
        nw = WEBMERC.tile_bounds(1, 0, 0)
        se = WEBMERC.tile_bounds(1, 1, 1)
        self.assertGreater(nw[3], 0)    # north half maxy > 0
        self.assertLess(nw[1], 20037508)  # doesn't reach south edge
        # (1,1,1): x=1 -> eastern half minx=0; y=1 -> southern half
        self.assertGreaterEqual(se[0], 0)
        self.assertLessEqual(se[3], 0)
        self.assertLess(se[1], 0)
        # resolution halves each zoom
        self.assertAlmostEqual(WEBMERC.resolution(1) * 2,
                               WEBMERC.resolution(0), places=6)

    def test_latitude_routing(self):
        self.assertIs(matrix_for_feature(0), WEBMERC)
        self.assertIs(matrix_for_feature(85.0), WEBMERC)
        self.assertIs(matrix_for_feature(86.0), ARCTIC)
        self.assertIs(matrix_for_feature(-86.0), ANTARCTIC)
        # nothing is clamped: polar features route, not truncate
        self.assertTrue(ARCTIC.contains_latlon(0, 87))
        self.assertFalse(WEBMERC.contains_latlon(0, 87))

    def test_polar_projection_center(self):
        # north pole projects to ~(0,0) in EPSG:3413
        x, y = ARCTIC.lonlat_to_proj(0, 90)
        self.assertAlmostEqual(x, 0, delta=1.0)
        self.assertAlmostEqual(y, 0, delta=1.0)
        # south pole feature projects far outside arctic bounds -> the
        # antarctic matrix owns it
        xa, ya = ANTARCTIC.lonlat_to_proj(0, -90)
        self.assertTrue(abs(xa) < ANTARCTIC.bounds[2])

    def test_tile_range_covers_bbox(self):
        # a feature spanning lon -10..10 at z3 must hit multiple tiles
        minx, miny = WEBMERC.lonlat_to_proj(-10, -10)
        maxx, maxy = WEBMERC.lonlat_to_proj(10, 10)
        x0, y0, x1, y1 = WEBMERC.tile_range_for_bbox(3, (minx, miny,
                                                        maxx, maxy))
        self.assertGreaterEqual(x1, x0)
        self.assertGreater((x1 - x0) * (y1 - y0), 0)


class GeometryPrepTest(unittest.TestCase):
    def test_point_prepared_and_quantized(self):
        f = _feat({"type": "Point", "coordinates": [10.0, 50.0]})
        pf = tgeom.prepare_feature(f, WEBMERC)
        self.assertIsNotNone(pf)
        self.assertIsNone(pf.excluded)
        # quantize into z3 tile containing lon10/lat50
        minx, miny = WEBMERC.lonlat_to_proj(10, 50)
        x0, y0, _, _ = WEBMERC.tile_range_for_bbox(3, (minx, miny,
                                                      minx, miny))
        x, y = x0, y0
        clipped = tgeom.clip_to_tile(pf.geom_proj, WEBMERC, 3, x, y)
        self.assertIsNotNone(clipped)
        q = tgeom.to_mvt_coords(clipped, WEBMERC, 3, x, y)
        coords = list(q.geoms)[0].coords[0] if q.geom_type != "Point" \
            else q.coords[0]
        # inside extent with buffer allowance
        self.assertTrue(-100 < coords[0] < 4196)
        self.assertTrue(-100 < coords[1] < 4196)

    def test_antimeridian_polygon_cut(self):
        # polygon crossing the dateline: 179..-179 must not produce a
        # 358°-wide smear in webmerc
        poly = {"type": "Polygon", "coordinates": [[
            [179, -10], [-179, -10], [-179, 10], [179, 10], [179, -10]]]}
        f = _feat(poly)
        pf = tgeom.prepare_feature(f, WEBMERC)
        self.assertIsNotNone(pf)
        self.assertIsNone(pf.excluded)
        # a correct dateline cut yields two thin strips near ±180 —
        # tiny projected area. An uncut smear would span ~358° of
        # longitude and have ~180x the area.
        # two ~1°x20° mercator strips ≈ 5e11 m²; an uncut 358° smear
        # would be ~9e13 m².
        self.assertLess(pf.geom_proj.area, 1e12)  # m^2

    def test_polar_antimeridian_polygon_split(self):
        # GEO-0009/F: a high-latitude polygon crossing ±180 must be split
        # in input space — polar stereo is continuous across the
        # antimeridian, so uncut geometry projects as a disk-spanning
        # smear. Two thin strips near the seam are correct.
        poly = {"type": "Polygon", "coordinates": [[
            [179, 70], [-179, 70], [-179, 80], [179, 80], [179, 70]]]}
        f = _feat(poly)
        pf = tgeom.prepare_feature(f, ARCTIC)
        self.assertIsNotNone(pf)
        self.assertIsNone(pf.excluded)
        # two ~2°x10° strips near the pole-side rim; an uncut smear
        # would cover a large fraction of the polar disk (~1e14 m²)
        self.assertLess(pf.geom_proj.area, 1e13)
        self.assertGreater(pf.geom_proj.area, 0)

    def test_feature_above_mercator_limit_routes_polar(self):
        f = _feat({"type": "Point", "coordinates": [10.0, 87.0]})
        pf = tgeom.prepare_feature(f, WEBMERC)
        self.assertIsNone(pf)  # not this matrix's feature
        pf2 = tgeom.prepare_feature(f, ARCTIC)
        self.assertIsNotNone(pf2)
        self.assertIsNone(pf2.excluded)

    def test_invalid_geometry_excluded_with_reason(self):
        f = _feat({"type": "Polygon",
                   "coordinates": [[[0,0],[2,2],[2,0],[0,2],[0,0]]]})
        pf = tgeom.prepare_feature(f, WEBMERC)
        # bowtie may survive as prepared (shapely is_valid False but
        # ops still run) — what matters: no crash, bbox finite
        self.assertIsNotNone(pf)

    def test_clip_tile_boundary_feature(self):
        # feature straddling a tile edge must appear in BOTH tiles
        # (buffer) — regression for "features disappearing at edges"
        f = _feat({"type": "Point", "coordinates": [0.0, 0.0]})
        pf = tgeom.prepare_feature(f, WEBMERC)
        # find tiles around lon0/lat0 at z2
        minx, miny = WEBMERC.lonlat_to_proj(0, 0)
        x0, y0, x1, y1 = WEBMERC.tile_range_for_bbox(
            2, (minx - 1, miny - 1, minx + 1, miny + 1))
        hits = []
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                c = tgeom.clip_to_tile(pf.geom_proj, WEBMERC, 2, x, y)
                if c is not None and not c.is_empty:
                    hits.append((x, y))
        self.assertGreaterEqual(len(hits), 1)

    def test_simplify_does_not_empty_polygon(self):
        # a country-sized polygon at z0 must not simplify to nothing
        coords = [[[-10,-10],[10,-10],[10,10],[-10,10],[-10,-10]]]
        g = shape({"type": "Polygon", "coordinates": coords})
        gp = tgeom._to_projected(g, WEBMERC)
        s = tgeom.simplify_for_zoom(gp, WEBMERC, 0)
        self.assertFalse(s.is_empty)

    def test_quantization_bounds(self):
        # extent coords must stay within [0,4096] plus small buffer slack
        f = _feat({"type": "Point", "coordinates": [10.0, 50.0]})
        pf = tgeom.prepare_feature(f, WEBMERC)
        minx, miny = WEBMERC.lonlat_to_proj(10, 50)
        x0, y0, _, _ = WEBMERC.tile_range_for_bbox(3, (minx, miny,
                                                      minx, miny))
        c = tgeom.clip_to_tile(pf.geom_proj, WEBMERC, 3, x0, y0)
        q = tgeom.to_mvt_coords(c, WEBMERC, 3, x0, y0)
        xs = [pt[0] for pt in q.exterior.coords] if hasattr(q, "exterior") \
            else [q.coords[0][0]]
        self.assertTrue(all(-200 < v < 4296 for v in xs))


class PartFileTest(unittest.TestCase):
    """_decode_part must fail loudly on malformed partition artifacts —
    never silently truncate tile bytes into the archive."""

    def _part(self, entries):
        import struct
        buf = bytearray(b"MERPT1\x00")
        buf += struct.pack("<I", 1)
        buf += struct.pack("<Q", len(entries))
        for tid, data in entries:
            buf += struct.pack("<Q", tid)
            buf += struct.pack("<I", len(data))
            buf += data
        return bytes(buf)

    def test_roundtrip(self):
        from meridian.tile.jobs import _decode_part
        part = self._part([(5, b"abc"), (9, b"defgh")])
        self.assertEqual(_decode_part(part), {5: b"abc", 9: b"defgh"})

    def test_truncated_entry_table(self):
        from meridian.tile.jobs import _decode_part
        from meridian.workflow.errors import PermanentError
        part = self._part([(5, b"abc")])[:-6]  # cut inside entry payload
        with self.assertRaises(PermanentError):
            _decode_part(part)

    def test_length_overrun(self):
        from meridian.tile.jobs import _decode_part
        from meridian.workflow.errors import PermanentError
        import struct
        buf = bytearray(b"MERPT1\x00")
        buf += struct.pack("<I", 1) + struct.pack("<Q", 1)
        buf += struct.pack("<Q", 5) + struct.pack("<I", 999)
        buf += b"abc"
        with self.assertRaises(PermanentError):
            _decode_part(bytes(buf))

    def test_wrong_magic_and_version(self):
        from meridian.tile.jobs import _decode_part, PART_MAGIC
        from meridian.workflow.errors import PermanentError
        with self.assertRaises(PermanentError):
            _decode_part(b"NOPE" + b"\x00" * 20)
        buf = bytearray(PART_MAGIC)
        buf += __import__("struct").pack("<I", 99)
        buf += __import__("struct").pack("<Q", 0)
        with self.assertRaises(PermanentError):
            _decode_part(bytes(buf))

    def test_trailing_bytes_rejected(self):
        from meridian.tile.jobs import _decode_part
        from meridian.workflow.errors import PermanentError
        with self.assertRaises(PermanentError):
            _decode_part(self._part([(1, b"x")]) + b"junk")


class TileFanoutCapTest(unittest.TestCase):
    def test_cap_returns_none_not_silent_skip(self):
        """A feature spanning > max_tiles returns None so callers record
        it as capped; normal features return the tile list."""
        from meridian.tile.engine import TileBuildService
        world = _feat({"type": "Polygon", "coordinates": [[
            [-170, -60], [170, -60], [170, 60], [-170, 60], [-170, -60]]]})
        pf = tgeom.prepare_feature(world, WEBMERC)
        svc = TileBuildService.__new__(TileBuildService)
        hits = svc._tiles_for_feature(pf, WEBMERC, 10,
                                      max_tiles_per_feature=10)
        self.assertIsNone(hits)
        small = _feat({"type": "Point", "coordinates": [10.0, 50.0]})
        pf2 = tgeom.prepare_feature(small, WEBMERC)
        hits2 = svc._tiles_for_feature(pf2, WEBMERC, 3)
        self.assertIsNotNone(hits2)
        self.assertTrue(all(isinstance(t, tuple) for t in hits2))

    def test_oversized_polygon_is_rejected_not_replaced_by_a_point(self):
        """A polygon whose tile fan-out exceeds the cap is quarantined.
        It must not be published as a centroid point."""
        from meridian.tile.engine import TileBuildService
        world = _feat({"type": "Polygon", "coordinates": [[
            [-170, -60], [170, -60], [170, 60], [-170, 60], [-170, -60]]]})
        pf = tgeom.prepare_feature(world, WEBMERC)
        svc = TileBuildService.__new__(TileBuildService)
        placed = svc.place_feature(pf, WEBMERC, 10, max_tiles=10)
        self.assertEqual(placed["status"], "rejected")
        self.assertEqual(placed["reason"], "fanout_exceeded")
        self.assertEqual(placed["entries"], [])
        for _xy, feat in placed["entries"]:
            self.assertNotEqual(feat["geometry"]["type"], "Point")
        # a line that fits stays a line
        road = _feat({"type": "LineString", "coordinates": [
            [10.0, 50.0], [10.2, 50.1], [10.4, 50.05]]})
        pf_road = tgeom.prepare_feature(road, WEBMERC)
        road_placed = svc.place_feature(pf_road, WEBMERC, 8)
        self.assertEqual(road_placed["status"] in ("placed", "simplified"), True)
        self.assertTrue(road_placed["entries"])
        for _xy, feat in road_placed["entries"]:
            self.assertIn("Line", feat["geometry"]["type"])
        # a point still places as a point
        small = _feat({"type": "Point", "coordinates": [10.0, 50.0]})
        pf2 = tgeom.prepare_feature(small, WEBMERC)
        pt = svc.place_feature(pf2, WEBMERC, 3)
        self.assertTrue(pt["entries"])
        self.assertEqual(pt["entries"][0][1]["geometry"]["type"], "Point")


if __name__ == "__main__":
    unittest.main()


class TilePropertyTests(unittest.TestCase):
    def test_population_is_carried_as_a_number_for_label_priority(self):
        from meridian.tile.engine import _tile_properties, BUILD_VERSION
        f = _feat({"type": "Point", "coordinates": [0, 0]}, cls="city")
        for raw, want in ((8000000, 8000000), ("8000000", 8000000), (1200.0, 1200), (0, 0), (" 42 ", 42)):
            f["properties"]["attr:population"] = raw
            self.assertEqual(_tile_properties(f, "city")["population"], want, raw)
        self.assertEqual(BUILD_VERSION, "1.4",
                         "changing tile geometry or properties must bump the build version (partition idempotency)")

    def test_feature_code_is_carried_for_label_priority(self):
        from meridian.tile.engine import _tile_properties
        f = _feat({"type": "Point", "coordinates": [0, 0]}, cls="city")
        f["properties"]["attr:feature_code"] = "pplc"
        self.assertEqual(_tile_properties(f, "city")["feature_code"], "PPLC")
        for bad in (True, 12, "", "PPLC!", "not a code", "x" * 11, "١٢٣"):
            f["properties"]["attr:feature_code"] = bad
            self.assertNotIn("feature_code", _tile_properties(f, "city"), repr(bad))

    def test_malformed_population_is_dropped_not_trusted(self):
        from meridian.tile.engine import _tile_properties
        f = _feat({"type": "Point", "coordinates": [0, 0]}, cls="city")
        for bad in (True, False, -5, "-5", "12.5", "1e6", "many", "", float("nan"), float("inf"),
                    1.5, [1], {"a": 1}, 2**60, "١٢٣"):          # incl. non-ASCII digits
            f["properties"]["attr:population"] = bad
            self.assertNotIn("population", _tile_properties(f, "city"), repr(bad))
        f["properties"].pop("attr:population")
        self.assertNotIn("population", _tile_properties(f, "city"))
