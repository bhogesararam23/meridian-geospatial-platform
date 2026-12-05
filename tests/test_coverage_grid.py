"""GEO-0011 M9-D: coverage grid + gap analysis. DB-backed."""
import json
import unittest

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.gateway import catalogue

BOUNDS = {"west": 7.0, "south": 46.0, "east": 9.0, "north": 47.0}


@requires_pg
class CoverageGridTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        c = self.conn
        c.execute("INSERT INTO sources (source_id, record)"
                  " VALUES ('src-g','{}') ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO datasets (dataset_id, provider_id, record)"
                  " VALUES ('ds-g','src-g','{}') ON CONFLICT DO NOTHING")
        rel = c.execute(
            "INSERT INTO releases (release_key, version, status, scope,"
            " manifest, manifest_sha256, licence_domains)"
            " VALUES ('rel-g',1,'active','{}','{}','x','{open}')"
            " RETURNING release_id").fetchone()[0]
        c.execute(
            "INSERT INTO tile_tilesets (tileset_key, release_id,"
            " matrix_id, min_zoom, max_zoom, status, pmtiles_locator,"
            " pmtiles_sha256, tile_count, manifest, created_by)"
            " VALUES ('vec-g',%s,'webmerc',0,8,'active','file:///x.pmtiles',"
            " 'deadbeef',1,%s::jsonb,'t')",
            (rel, json.dumps({"bounds": BOUNDS})))
        c.commit()

    def tearDown(self):
        self.conn.close()

    def test_deg2tile_known_values(self):
        # (0,0) is the centre tile at every zoom z>=1; z0 has one tile
        self.assertEqual(catalogue._deg2tile(0, 0, 0), (0, 0))
        for z in (1, 4, 8):
            self.assertEqual(catalogue._deg2tile(0, 0, z),
                             (2 ** (z - 1), 2 ** (z - 1)))
        # Null Island at z0 is the only tile
        self.assertEqual(catalogue._deg2tile(-179, -85, 0), (0, 0))
        # latitude clamps at mercator limit
        x, y = catalogue._deg2tile(0, 89, 2)
        self.assertEqual(y, 0)

    def test_grid_reports_vector_cells(self):
        g = catalogue.coverage_grid(self.conn, zoom=4)
        vec = g["families"]["vector_tiles"]
        self.assertGreater(len(vec), 0)
        # all reported cells must lie inside the seeded bounds' span
        cells = {tuple(c) for c in vec}
        expected = catalogue._bounds_cells(BOUNDS, 4)
        self.assertTrue(cells <= expected)
        self.assertEqual(g["cell_counts"]["vector_tiles"], len(vec))
        self.assertEqual(g["search"], "global")

    def test_grid_zoom_validation(self):
        with self.assertRaises(ValueError):
            catalogue.coverage_grid(self.conn, zoom=11)

    def test_gaps_inside_coverage_empty(self):
        r = catalogue.coverage_gaps(self.conn, BOUNDS, zoom=4,
                                    family="vector_tiles")
        self.assertEqual(r["gap_count"], 0)
        self.assertEqual(r["covered"], r["cells_in_bbox"])

    def test_gaps_outside_coverage_full(self):
        far = [-120.0, 30.0, -110.0, 40.0]
        r = catalogue.coverage_gaps(self.conn, far, zoom=4,
                                    family="vector_tiles")
        self.assertEqual(r["gap_count"], r["cells_in_bbox"])
        self.assertGreater(r["gap_count"], 0)

    def test_gaps_partial_coverage(self):
        # bbox straddling the seeded bounds' western edge
        # z8 cells (~1.4°): cell fully west of bounds.west=7.0 must
        # start inside the bbox — 5.0 puts cell x131 (4.2–5.6°E) in
        straddle = [5.0, 46.0, 8.0, 47.0]
        r = catalogue.coverage_gaps(self.conn, straddle, zoom=8,
                                    family="vector_tiles")
        self.assertGreater(r["gap_count"], 0)
        self.assertGreater(r["covered"], 0)

    def test_gaps_unknown_family(self):
        r = catalogue.coverage_gaps(self.conn, BOUNDS, zoom=4,
                                    family="nonexistent")
        self.assertEqual(r["gap_count"], r["cells_in_bbox"])


if __name__ == "__main__":
    unittest.main()
