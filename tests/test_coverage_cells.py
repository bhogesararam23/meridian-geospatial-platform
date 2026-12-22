"""GEO-0011 M9-D: persistent measured coverage + gap attribution."""
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from test_geonames_bulk import _feature, _zip, _seed, DS  # noqa: E402
from test_search_db import _seed_rich_entity, _build_release  # noqa: E402


def tile(lon, lat, z):
    n = 2 ** z
    x = int(math.floor((lon + 180) / 360 * n))
    r = math.radians(lat)
    y = int(math.floor((1 - math.log(math.tan(r) + 1 / math.cos(r))
                        / math.pi) / 2 * n))
    return x, y


@requires_pg
class CoverageCellsTest(unittest.TestCase):
    def setUp(self):
        from meridian import coverage
        from meridian.ingest import geonames_bulk as gb
        self.cov = coverage
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        _seed(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        feats = [
            _feature(1, "Zurich", 47.37, 8.54, cc="CH"),
            _feature(2, "Zurich2", 47.371, 8.541, cc="CH"),  # same cell
            _feature(3, "Bern", 46.95, 7.45, cc="CH"),
            _feature(4, "Tokyo", 35.69, 139.69, cc="JP"),
            _feature(5, "Osaka", 34.69, 135.50, cc="JP"),
            _feature(6, "Alert", 85.5, -62.3, cc="CA"),       # > 85.05 N
            _feature(7, "Lake", 46.4, 6.5, cc="CH", fc="H", code="LK"),
        ]
        fz = Path(self.tmp.name) / "all.zip"
        self.fsha = _zip(fz, "allCountries.txt", feats)
        gb.stage_features(self.conn, fz, dataset_id=DS,
                          snapshot_sha256=self.fsha, licence_domain="open")

    def tearDown(self):
        self.conn.close()

    def _staged(self, **kw):
        return self.cov.build_staged(self.conn, dataset_id=DS,
                                     snapshot_sha256=self.fsha, **kw)

    def test_tile_math_matches_independent_implementation(self):
        self._staged()
        got = {(r[0], r[1]): r[2] for r in self.conn.execute(
            "SELECT x, y, sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8 GROUP BY x, y").fetchall()}
        want: dict = {}
        for lon, lat in [(8.54, 47.37), (8.541, 47.371), (7.45, 46.95),
                         (139.69, 35.69), (135.50, 34.69), (6.5, 46.4)]:
            want[tile(lon, lat, 8)] = want.get(tile(lon, lat, 8), 0) + 1
        self.assertEqual(got, want)

    def test_out_of_range_points_counted_not_dropped(self):
        res = self._staged()
        self.assertEqual(res["features_seen"], 7)
        self.assertEqual(res["features_out_of_range"], 1)   # Alert 85.5N
        self.assertEqual(res["features_binned"], 6)
        self.assertEqual(res["features_seen"],
                         res["features_binned"]
                         + res["features_out_of_range"])

    def test_class_filter_and_zoom_aggregation_conserve_counts(self):
        res = self._staged(feature_classes=["P"])
        self.assertEqual(res["features_binned"], 5)         # lake excluded
        for z in range(0, 9):
            tot = self.conn.execute(
                "SELECT sum(feature_count) FROM coverage_cells WHERE"
                " layer='staged' AND zoom=%s", (z,)).fetchone()[0]
            self.assertEqual(tot, 5, f"zoom {z}")
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM coverage_cells WHERE zoom=0").fetchone()[0],
            2)   # CH and JP rows within the single z0 cell

    def test_rebuild_is_idempotent_and_replaces(self):
        a = self._staged()
        b = self._staged()
        self.assertEqual(a["cells_at_base"], b["cells_at_base"])
        n = self.conn.execute(
            "SELECT count(*) FROM coverage_cells WHERE layer='staged'"
        ).fetchone()[0]
        self._staged()
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM coverage_cells WHERE layer='staged'"
        ).fetchone()[0], n)

    def test_append_points_increments_existing_cell(self):
        self._staged(feature_classes=["P"])
        before = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        # Same Zurich cell as seeded feature 1
        delta = self.cov.append_points(
            self.conn, layer="staged", dataset_id=DS,
            snapshot_sha256=self.fsha,
            points=[(8.5401, 47.3701, "CH")])
        self.assertEqual(delta["appended"], 1)
        after = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        self.assertEqual(int(after), int(before) + 1)
        # Coarser zooms still conserve
        for z in range(0, 9):
            tot = self.conn.execute(
                "SELECT sum(feature_count) FROM coverage_cells WHERE"
                " layer='staged' AND zoom=%s", (z,)).fetchone()[0]
            self.assertEqual(int(tot), int(after), f"zoom {z}")

    def test_append_points_requires_prior_build(self):
        with self.assertRaises(ValueError):
            self.cov.append_points(
                self.conn, layer="staged", dataset_id=DS,
                snapshot_sha256="deadbeef" * 8,
                points=[(8.54, 47.37, "CH")])

    def test_append_points_aggregates_same_cell(self):
        self._staged(feature_classes=["P"])
        before = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        delta = self.cov.append_points(
            self.conn, layer="staged", dataset_id=DS,
            snapshot_sha256=self.fsha,
            points=[(8.5401, 47.3701, "CH"),
                    (8.5402, 47.3702, "CH"),
                    (8.5403, 47.3703, "CH")])
        self.assertEqual(delta["appended"], 3)
        self.assertEqual(delta["cells_touched"], 1)
        after = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        self.assertEqual(int(after), int(before) + 3)

    def test_append_points_counts_out_of_range(self):
        self._staged(feature_classes=["P"])
        before = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        delta = self.cov.append_points(
            self.conn, layer="staged", dataset_id=DS,
            snapshot_sha256=self.fsha,
            points=[(8.54, 47.37, "CH"), (0.0, 86.0, "XX")])
        self.assertEqual(delta["appended"], 1)
        self.assertEqual(delta["out_of_range"], 1)
        after = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        self.assertEqual(int(after), int(before) + 1)

    def test_append_points_oor_only_touches_no_cells(self):
        self._staged(feature_classes=["P"])
        before = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        delta = self.cov.append_points(
            self.conn, layer="staged", dataset_id=DS,
            snapshot_sha256=self.fsha,
            points=[(0.0, 86.0, "XX"), (200.0, 0.0, "YY")])
        self.assertEqual(delta["appended"], 0)
        self.assertEqual(delta["out_of_range"], 2)
        self.assertEqual(delta["cells_touched"], 0)
        after = self.conn.execute(
            "SELECT sum(feature_count) FROM coverage_cells WHERE"
            " layer='staged' AND zoom=8").fetchone()[0]
        self.assertEqual(int(after), int(before))

    def test_attribution_against_real_regional_generation(self):
        from meridian.canonical.service import CanonicalService
        from meridian.search.service import SearchService
        csvc = CanonicalService(self.conn, actor="t")
        csvc.trusted = True
        for nm, cc, pt in [("Zurich", "CH", (8.54, 47.37)),
                           ("Bern", "CH", (7.45, 46.95))]:
            _seed_rich_entity(self.conn, csvc, name=nm, cls="city",
                              point=pt, extra_asserts={
                                  "country_code": cc, "feature_class": "P",
                                  "feature_code": "PPL",
                                  "population": 1000})
        self.conn.commit()
        rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        s = SearchService(self.conn)
        gid = s.start_generation(rel["release_id"], scope="ch",
                                 countries=["CH"])
        self.conn.commit()
        s.build_generation(gid)
        s.validate_generation(gid)
        s.activate_generation(gid)
        self._staged(feature_classes=["P", "A"])
        layers = self.cov.build_search_layers(self.conn)
        self.assertEqual([layer["layer"] for layer in layers], ["search:ch"])
        att = self.cov.attribution(self.conn, zoom=8)
        by = {c["country"]: c for c in att["countries"]}
        self.assertEqual(by["JP"]["unserved_features"], 2)
        self.assertEqual(by["JP"]["served_ratio"], 0.0)
        self.assertEqual(by["CH"]["unserved_cells"], 0)
        # 3 staged P/A CH points. Zurich and Zurich2 share a cell that
        # the index serves once; Bern is its own served cell. Served
        # is the indexed count (1 + 1), not a clip of the staged count.
        self.assertEqual(by["CH"]["staged_features"], 3)
        self.assertEqual(by["CH"]["served_features"], 2)
        self.assertEqual(by["CH"]["unserved_features"], 1)
        self.assertEqual(att["promote_next"][0], "JP")
        grid = self.cov.cell_grid(self.conn, zoom=8)
        self.assertEqual(grid["summary"]["unserved_cells"], 2)   # Tokyo,Osaka
        # retire the region: its layer must disappear from the index
        self.conn.execute(
            "UPDATE search_index_generations SET status='retired'"
            " WHERE generation_id=%s", (gid,))
        self.conn.commit()
        self.assertEqual(self.cov.build_search_layers(self.conn), [])
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM coverage_cells WHERE layer LIKE"
            " 'search:%%'").fetchone()[0], 0)
        att = self.cov.attribution(self.conn, zoom=8)
        self.assertEqual({c["country"]: c["served_ratio"]
                          for c in att["countries"]},
                         {"CH": 0.0, "JP": 0.0})

    def test_non_point_geometry_is_not_reported_as_out_of_range(self):
        """Review finding: polygons/lines have no ST_X/ST_Y; they must be
        counted as non-point, not as polar-latitude points (and must not
        crash the build)."""
        from meridian.canonical.geometry import geojson_to_wkb
        run = self.conn.execute(
            "SELECT run_id FROM extraction_runs LIMIT 1").fetchone()[0]
        poly = geojson_to_wkb({"type": "Polygon", "coordinates": [[
            [8, 46], [9, 46], [9, 47], [8, 47], [8, 46]]]})
        self.conn.execute(
            "INSERT INTO source_records (run_id, dataset_id,"
            " snapshot_sha256, source_native_id, attributes, geometry_wkb,"
            " licence_domain, adapter, adapter_version) VALUES"
            " (%s,%s,%s,'poly1','{\"country_code\":\"CH\","
            "\"feature_class\":\"A\"}'::jsonb,%s,'open','geonames',%s)",
            (run, DS, self.fsha, poly,
             __import__("meridian.extract.adapters",
                        fromlist=["x"]).ADAPTERS["geonames"]["version"]))
        self.conn.commit()
        res = self._staged()
        self.assertEqual(res["features_seen"], 8)
        self.assertEqual(res["features_non_point"], 1)
        self.assertEqual(res["features_out_of_range"], 1)     # Alert only
        self.assertEqual(res["features_binned"], 6)
        self.assertEqual(res["features_seen"], res["features_binned"]
                         + res["features_out_of_range"]
                         + res["features_non_point"])

    def test_bbox_filter_and_validation(self):
        self._staged()
        g = self.cov.cell_grid(self.conn, zoom=6, bbox=[130, 30, 145, 40])
        self.assertTrue(g["cells"])
        self.assertTrue(all(c["country"] == "JP" for c in g["cells"]))
        with self.assertRaises(ValueError):
            self.cov.cell_grid(self.conn, zoom=99)
        with self.assertRaises(ValueError):
            self.cov.cell_grid(self.conn, zoom=4, bbox=[10, 0, 5, 1])

    def test_status_reports_builds(self):
        self._staged()
        st = self.cov.status(self.conn)["builds"]
        self.assertEqual(st[0]["layer"], "staged")
        self.assertEqual(st[0]["features_seen"], 7)


if __name__ == "__main__":
    unittest.main()
