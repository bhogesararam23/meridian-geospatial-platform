"""GEO-0011 M9 §12: source freshness checks — state derivation,
recording, and the report view. DB-backed; skips without PostGIS."""
import unittest

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian import freshness


def _seed_dataset(conn, dataset_id="ds-fresh", access=None):
    rec = {"access": access or {
        "access_mechanism": "direct_download",
        "download_urls": [{"url": "https://example.org/data.zip"}]}}
    conn.execute(
        "INSERT INTO sources (source_id, record) VALUES ('src-fresh','{}')"
        " ON CONFLICT DO NOTHING")
    conn.execute(
        "INSERT INTO datasets (dataset_id, provider_id, record)"
        " VALUES (%s,'src-fresh',%s::jsonb) ON CONFLICT DO NOTHING",
        (dataset_id, __import__("json").dumps(rec)))
    conn.commit()


def _probe(status=200, etag='"v1"', lm="Mon, 01 Jan 2024 00:00:00 GMT",
           length=100):
    def opener(url, timeout):
        return {"http_status": status, "etag": etag,
                "last_modified": lm, "content_length": length,
                "final_url": url}
    return opener


@requires_pg
class FreshnessDbTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_first_check_is_baseline_current(self):
        _seed_dataset(self.conn)
        r = freshness.check_dataset(self.conn, "ds-fresh",
                                    opener=_probe())
        self.assertEqual(r["status"], "current")
        self.assertEqual(r["url"], "https://example.org/data.zip")

    def test_changed_on_header_diff(self):
        _seed_dataset(self.conn)
        freshness.check_dataset(self.conn, "ds-fresh", opener=_probe())
        r = freshness.check_dataset(
            self.conn, "ds-fresh", opener=_probe(etag='"v2"'))
        self.assertEqual(r["status"], "changed")

    def test_current_when_headers_match(self):
        _seed_dataset(self.conn)
        freshness.check_dataset(self.conn, "ds-fresh", opener=_probe())
        r = freshness.check_dataset(self.conn, "ds-fresh",
                                    opener=_probe())
        self.assertEqual(r["status"], "current")

    def test_unavailable_on_network_error(self):
        _seed_dataset(self.conn)
        def bad(url, timeout):
            return {"error": "ConnectError: refused"}
        r = freshness.check_dataset(self.conn, "ds-fresh", opener=bad)
        self.assertEqual(r["status"], "unavailable")
        self.assertIn("ConnectError", r["detail"])

    def test_unavailable_on_http_error(self):
        _seed_dataset(self.conn)
        r = freshness.check_dataset(self.conn, "ds-fresh",
                                    opener=_probe(status=503))
        self.assertEqual(r["status"], "unavailable")

    def test_not_monitorable_without_url(self):
        _seed_dataset(self.conn,
                      access={"access_mechanism": "api",
                              "landing_page": "https://x.org"})
        r = freshness.check_dataset(self.conn, "ds-fresh",
                                    opener=_probe())
        self.assertEqual(r["status"], "not_monitorable")
        self.assertIsNone(r["url"])

    def test_unknown_dataset_raises(self):
        with self.assertRaises(KeyError):
            freshness.check_dataset(self.conn, "nope", opener=_probe())

    def test_report_states(self):
        _seed_dataset(self.conn, "ds-a")
        _seed_dataset(self.conn, "ds-b",
                      access={"access_mechanism": "api"})
        freshness.check_dataset(self.conn, "ds-a", opener=_probe())
        freshness.check_dataset(self.conn, "ds-b", opener=_probe())
        rep = freshness.report(self.conn)
        by_id = {d["dataset_id"]: d for d in rep["datasets"]}
        self.assertEqual(by_id["ds-a"]["state"], "current")
        self.assertEqual(by_id["ds-b"]["state"], "not_monitorable")
        self.assertEqual(rep["summary"]["current"], 1)
        self.assertEqual(rep["summary"]["not_monitorable"], 1)


if __name__ == "__main__":
    unittest.main()
