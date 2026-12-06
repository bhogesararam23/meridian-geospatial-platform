"""GEO-0011 M9-E: spatial bins, streaming parse, geometry policy.

No database. Proves a partition reads its cell, not the whole release,
and that lines/polygons are not rewritten as centroid points.
"""
import io
import json
import sys
import tempfile
import tracemalloc
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.storage import LocalStore  # noqa: E402
from meridian.tile.matrix import WEBMERC  # noqa: E402
from meridian.tile.spatial import (  # noqa: E402
    INDEX_ZOOM, SpatialIndexError, _cells_for_matrix, index_features,
    iter_bin_features, iter_geojson_features, owned_tile_range, units_for)


def _pt(lon, lat, eid):
    return {"type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {"entity_id": eid, "entity_class": "city",
                           "attr:name": eid}}


class StreamTests(unittest.TestCase):
    def test_streams_features_without_a_document_dom(self):
        feats = [_pt(10 + i * 0.001, 50, f"e{i}") for i in range(800)]
        raw = json.dumps({"type": "FeatureCollection",
                          "features": feats}).encode()
        tracemalloc.start()
        json.loads(raw)
        _cur, dom_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        tracemalloc.start()
        n = 0
        for _feat in iter_geojson_features(io.BytesIO(raw)):
            n += 1
        _cur, stream_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(n, 800)
        self.assertLess(stream_peak, dom_peak)

    def test_unicode_and_truncation(self):
        raw = json.dumps({"type": "FeatureCollection", "features": [
            _pt(139.7, 35.7, "東京")]}).encode()
        got = list(iter_geojson_features(io.BytesIO(raw)))
        self.assertEqual(got[0]["properties"]["entity_id"], "東京")
        with self.assertRaises(SpatialIndexError):
            list(iter_geojson_features(io.BytesIO(b'{"type":"FeatureCollection"')))


class BinTests(unittest.TestCase):
    def test_distant_points_land_in_different_bins(self):
        london = _pt(-0.12, 51.5, "london")
        tokyo = _pt(139.69, 35.68, "tokyo")
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalStore(Path(tmp))
            indexed = index_features(iter([london, tokyo]), store, ["webmerc"])
            self.assertEqual(indexed["features_seen"], 2)
            self.assertGreaterEqual(len(indexed["bins"]), 2)
            counts = [b["features"] for b in indexed["bins"].values()]
            self.assertEqual(sorted(counts), [1, 1])
            # a fine-zoom unit reads one bin, not both features
            units = [u for u in units_for("webmerc", [0, 1, INDEX_ZOOM],
                                          indexed["bins"])
                     if u["cell"] is not None]
            self.assertEqual(len(units), 2)
            for unit in units:
                seen = list(iter_bin_features(unit["bin_locators"]))
                self.assertEqual(len(seen), 1)
            coarse = [u for u in units_for("webmerc", [0], indexed["bins"])]
            self.assertEqual(len(coarse), 1)
            self.assertIsNone(coarse[0]["cell"])
            self.assertEqual(len(list(iter_bin_features(
                coarse[0]["bin_locators"]))), 2)
            grouped = units_for("webmerc", [0, 1, 2], indexed["bins"])
            self.assertEqual(len(grouped), 1)
            self.assertEqual(grouped[0]["zooms"], [0, 1, 2])

    def test_parent_cell_owns_the_projected_tile(self):
        from meridian.tile.engine import TileBuildService
        from meridian.tile import geom as tgeom
        feat = _pt(10.0, 50.0, "p")
        cells = _cells_for_matrix(feat, WEBMERC, INDEX_ZOOM)
        self.assertEqual(len(cells), 1)
        pf = tgeom.prepare_feature(feat, WEBMERC)
        svc = TileBuildService.__new__(TileBuildService)
        placed = svc.place_feature(pf, WEBMERC, INDEX_ZOOM + 2)
        self.assertTrue(placed["entries"])
        x, y = placed["entries"][0][0]
        shift = 2
        parent = (x >> shift, y >> shift)
        self.assertEqual(parent, cells[0])
        owned = owned_tile_range(INDEX_ZOOM + 2, cells[0], INDEX_ZOOM)
        self.assertTrue(owned[0] <= x <= owned[2] and owned[1] <= y <= owned[3])
        other = (cells[0][0] + 1, cells[0][1])
        missed = svc.place_feature(
            pf, WEBMERC, INDEX_ZOOM + 2,
            owned_range=owned_tile_range(INDEX_ZOOM + 2, other, INDEX_ZOOM))
        self.assertEqual(missed["entries"], [])
        self.assertEqual(missed["status"], "placed")

    def test_antimeridian_line_is_not_binned_globally(self):
        feat = {"type": "Feature",
                "geometry": {"type": "LineString",
                             "coordinates": [[170.0, 10.0], [-170.0, 10.0]]},
                "properties": {"entity_id": "date", "entity_class": "road"}}
        cells = _cells_for_matrix(feat, WEBMERC, INDEX_ZOOM)
        self.assertGreater(len(cells), 0)
        self.assertLess(len(cells), 16, cells)

    def test_multipolygon_and_long_line_keep_their_types(self):
        from meridian.tile.engine import TileBuildService
        from meridian.tile import geom as tgeom
        svc = TileBuildService.__new__(TileBuildService)
        mp = {"type": "Feature", "properties": {"entity_id": "mp",
                                                "entity_class": "admin"},
              "geometry": {"type": "MultiPolygon", "coordinates": [
                  [[[-1, 50], [0, 50], [0, 51], [-1, 51], [-1, 50]]],
                  [[[2, 48], [3, 48], [3, 49], [2, 49], [2, 48]]],
              ]}}
        placed = svc.place_feature(tgeom.prepare_feature(mp, WEBMERC), WEBMERC, 6)
        self.assertTrue(placed["entries"])
        types = {feat["geometry"]["type"] for _xy, feat in placed["entries"]}
        self.assertTrue(types <= {"Polygon", "MultiPolygon"}, types)
        road = {"type": "Feature", "properties": {"entity_id": "rd",
                                                  "entity_class": "road"},
                "geometry": {"type": "LineString", "coordinates": [
                    [i * 0.05, 45.0 + (i % 3) * 0.01] for i in range(40)]}}
        rplaced = svc.place_feature(
            tgeom.prepare_feature(road, WEBMERC), WEBMERC, 8, max_vertices=6)
        self.assertEqual(rplaced["status"], "rejected")
        self.assertEqual(rplaced["entries"], [])

    def test_bin_checksum_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalStore(Path(tmp))
            indexed = index_features(iter([_pt(10, 50, "a")]), store,
                                     ["webmerc"])
            spec = next(iter(indexed["bins"].values()))
            spec = dict(spec, sha256="0" * 64)
            with self.assertRaises(SpatialIndexError):
                list(iter_bin_features([spec]))


if __name__ == "__main__":
    unittest.main()
