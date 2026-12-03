#!/usr/bin/env python3
"""GEO-0007 L: search API HTTP tests — FastAPI TestClient over the real
DB. Covers every v1 endpoint plus input-validation error paths."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from test_search_db import _seed_rich_entity, _build_release  # noqa: E402


@requires_pg
class SearchServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.search.server import app
        cls.client = TestClient(app)

    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        self.svc = CanonicalService(self.conn, actor="test")
        self.svc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()
        _seed_rich_entity(self.conn, self.svc, name="Testville",
                          cls="city", point=(10.0, 50.0),
                          extra_asserts={"country_code": "TST",
                                         "population": 1000})
        self.rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        from meridian.search.service import SearchService
        svc = SearchService(self.conn)
        gid = svc.start_generation(self.rel["release_id"])
        svc.build_generation(gid)
        svc.validate_generation(gid)
        svc.activate_generation(gid)
        self.conn.commit()

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

    def test_active_index(self):
        r = self.client.get("/v1/indexes/active")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIsNotNone(body["generation_id"])
        self.assertGreater(body["doc_count"], 0)

    def test_index_list(self):
        r = self.client.get("/v1/indexes")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["generations"])

    def test_search(self):
        r = self.client.get("/v1/search", params={"q": "Testville"})
        self.assertEqual(r.status_code, 200)
        results = r.json()["results"]
        self.assertTrue(results)
        self.assertEqual(results[0]["name"], "Testville")

    def test_search_missing_q(self):
        r = self.client.get("/v1/search")
        self.assertEqual(r.status_code, 422)  # FastAPI required param

    def test_search_empty_q(self):
        r = self.client.get("/v1/search", params={"q": "   "})
        self.assertEqual(r.status_code, 400)

    def test_search_bad_type(self):
        r = self.client.get("/v1/search",
                            params={"q": "x", "type": "bogus"})
        self.assertEqual(r.status_code, 400)

    def test_search_bad_bbox(self):
        r = self.client.get("/v1/search",
                            params={"q": "x", "bbox": "1,2,3"})
        self.assertEqual(r.status_code, 400)

    def test_forward(self):
        r = self.client.get("/v1/geocode/forward",
                            params={"q": "Testville"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["results"])

    def test_structured(self):
        r = self.client.get("/v1/geocode/structured",
                            params={"country": "TST"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["results"])

    def test_structured_empty(self):
        r = self.client.get("/v1/geocode/structured")
        self.assertEqual(r.status_code, 400)

    def test_reverse(self):
        r = self.client.get("/v1/geocode/reverse",
                            params={"lat": 50.0, "lon": 10.0})
        self.assertEqual(r.status_code, 200)
        self.assertIn("results", r.json())

    def test_reverse_bad_lat(self):
        r = self.client.get("/v1/geocode/reverse",
                            params={"lat": 95.0, "lon": 10.0})
        self.assertEqual(r.status_code, 422)

    def test_autocomplete(self):
        r = self.client.get("/v1/autocomplete", params={"q": "test"})
        self.assertEqual(r.status_code, 200)
        names = [s["name"] for s in r.json()["suggestions"]]
        self.assertIn("Testville", names)


if __name__ == "__main__":
    unittest.main()
