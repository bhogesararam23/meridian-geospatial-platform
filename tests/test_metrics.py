"""GEO-0011 M9-N: Prometheus metrics — bounded memory, valid exposition,
label safety, and the admin-gated gateway endpoint."""
import os
import re
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from meridian import observability as ob  # noqa: E402

SAMPLE = re.compile(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{(?:[a-zA-Z_][a-zA-Z0-9_]*="(?:[^"\\]|\\.)*"(?:,|(?=\})))*\})? (-?[0-9.]+(?:e[+-]?[0-9]+)?|\+Inf|NaN)$')


def parse(text):
    """Strict-enough parser of Prometheus text format 0.0.4; raises on any
    malformed line. Returns {metric_name: [(labels-str, value)]} and types."""
    types, samples = {}, {}
    assert text == "" or text.endswith("\n")
    for ln in text.splitlines():
        if not ln:
            raise AssertionError("blank line")
        if ln.startswith("# TYPE "):
            _, _, name, typ = ln.split(" ", 3)
            assert typ in ("counter", "gauge", "histogram"), ln
            assert name not in types, f"duplicate TYPE {name}"
            types[name] = typ
        elif ln.startswith("#"):
            assert ln.startswith("# HELP "), ln
        else:
            m = SAMPLE.match(ln)
            assert m, f"malformed sample line: {ln!r}"
            samples.setdefault(m.group(1), []).append((m.group(2) or "", float(m.group(3).replace("+Inf", "inf"))))
    return types, samples


class Base(unittest.TestCase):
    def setUp(self):
        ob.METRICS.clear()
        ob.LABELLED.clear()
        ob.TIMINGS.clear()


class Exposition(Base):
    def test_counters_and_histograms_are_valid_text_format(self):
        ob.incr("extraction.records_accepted", 3)
        ob.incr("gateway.requests", family="search", status="200")
        ob.incr("gateway.requests", 2, family="search", status="429")
        for v in (0.004, 0.02, 0.3, 40.0):
            ob.observe_timing("gateway.request", v, family="search")
        types, samples = parse(ob.prometheus_text({"service": "t", "version": "1"}))
        self.assertEqual(types["meridian_extraction_records_accepted_total"], "counter")
        self.assertEqual(types["meridian_gateway_request_seconds"], "histogram")
        self.assertEqual(types["meridian_build_info"], "gauge")
        self.assertEqual(sorted(v for _, v in samples["meridian_gateway_requests_total"]), [1.0, 2.0])
        b = {lab: v for lab, v in samples["meridian_gateway_request_seconds_bucket"]}
        inf = [v for lab, v in b.items() if 'le="+Inf"' in lab][0]
        self.assertEqual(inf, 4.0)
        # cumulative and monotone, +Inf == _count, sum is right
        cum = [v for lab, v in samples["meridian_gateway_request_seconds_bucket"]]
        self.assertEqual(cum, sorted(cum))
        self.assertEqual(samples["meridian_gateway_request_seconds_count"][0][1], 4.0)
        self.assertAlmostEqual(samples["meridian_gateway_request_seconds_sum"][0][1], 40.324, places=6)
        # 40 s lands only in +Inf (> the 30 s top bucket)
        top = [v for lab, v in b.items() if 'le="30.0"' in lab][0]
        self.assertEqual(top, 3.0)

    def test_labelled_series_are_capped(self):
        for i in range(ob._MAX_SERIES_PER_METRIC + 5):
            ob.incr("search.federation", mode=f"m{i}")
        self.assertLessEqual(
            sum(1 for name, _ in ob.LABELLED if name == "search.federation"),
            ob._MAX_SERIES_PER_METRIC)
        self.assertGreater(ob.LABELLED.get(
            ("metrics_series_dropped", (("metric", "search.federation"),)), 0), 0)

    def test_hostile_names_and_label_values_cannot_break_the_format(self):
        ob.incr("weird name!{}\n# TYPE x counter", family='a"b\\c\nd', status="200")
        ob.observe_timing("t.imer-1", 0.1, k='x"y')
        text = ob.prometheus_text()
        parse(text)                                       # still well-formed
        self.assertNotIn("\n# TYPE x counter", text.replace("# TYPE meridian_", ""))
        self.assertIn('a\\"b\\\\c\\nd', text)

    def test_empty_registry_is_valid(self):
        self.assertEqual(parse(ob.prometheus_text()), ({}, {}))

    def test_extra_labels_attach_worker(self):
        ob.incr("gateway.requests", family="tiles", status="200")
        text = ob.prometheus_text(extra_labels={"worker": "4242"})
        self.assertIn('worker="4242"', text)

    def test_snapshot_shape_is_unchanged_for_ops(self):
        ob.observe_timing("workflow.stage.x", 0.5)
        ob.observe_timing("workflow.stage.x", 1.5)
        s = ob.metrics_snapshot()["timings"]["workflow.stage.x"]
        self.assertEqual((s["count"], s["mean_ms"], s["max_ms"]), (2, 1000.0, 1500.0))


class Bounded(Base):
    def test_memory_does_not_grow_with_observations(self):
        # REGRESSION: TIMINGS held one float per observation, forever
        ob.observe_timing("m", 0.1)
        h = ob.TIMINGS[("m", ())]
        size0 = len(h.counts)
        for i in range(200_000):
            ob.observe_timing("m", (i % 100) / 100.0)
        self.assertEqual(len(h.counts), size0)
        self.assertEqual(h.count, 200_001)
        self.assertEqual(sum(h.counts), h.count)

    def test_threads_do_not_lose_updates(self):
        def work():
            for _ in range(5000):
                ob.incr("c", family="x", status="200")
                ob.observe_timing("t", 0.01, family="x")
        ts = [threading.Thread(target=work) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(ob.LABELLED[("c", (("family", "x"), ("status", "200")))], 40000)
        self.assertEqual(ob.TIMINGS[("t", (("family", "x"),))].count, 40000)


from db_util import requires_pg  # noqa: E402


@requires_pg
class GatewayEndpoint(Base):
    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient
        from meridian.db import connect
        from meridian.gateway import auth, server
        os.environ["MERIDIAN_ADMIN_TOKEN"] = "metrics-admin"
        self.conn = connect()
        self.key = auth.create_key(self.conn, actor="t", scopes=list(auth.SCOPES),
                                   environment="dev", rate_limit_rpm=100000)["api_key"]
        self.c = TestClient(server.app)

    def tearDown(self):
        self.conn.close()

    def test_metrics_is_admin_gated_and_fail_closed(self):
        self.assertEqual(self.c.get("/metrics").status_code, 403)
        self.assertEqual(self.c.get("/metrics", headers={"X-Admin-Token": "wrong"}).status_code, 403)
        # an ordinary API key is not enough
        self.assertEqual(self.c.get("/metrics", headers={"Authorization": f"Bearer {self.key}"}).status_code, 403)
        saved = os.environ.pop("MERIDIAN_ADMIN_TOKEN")
        try:
            self.assertEqual(self.c.get("/metrics", headers={"X-Admin-Token": ""}).status_code, 403,
                             "no configured token must never mean open access")
        finally:
            os.environ["MERIDIAN_ADMIN_TOKEN"] = saved

    def test_requests_are_counted_by_family_and_status_including_early_rejections(self):
        h = {"Authorization": f"Bearer {self.key}"}
        self.c.get("/v1/data/freshness", headers=h)                       # 200 (or 5xx) data
        self.c.get("/v1/data/freshness")                                  # 401 early reject
        self.c.get("/v1/admin/keys", headers=h)                           # 401 admin w/o token
        r = self.c.get("/metrics", headers={"X-Admin-Token": "metrics-admin"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers["content-type"].startswith("text/plain; version=0.0.4"))
        types, samples = parse(r.text)
        reqs = {lab: v for lab, v in samples["meridian_gateway_requests_total"]}
        flat = " ".join(reqs)
        self.assertIn('family="data"', flat)
        self.assertTrue(any('family="data"' in k and 'status="401"' in k for k in reqs), reqs)
        self.assertTrue(any('family="admin"' in k and 'status="401"' in k for k in reqs), reqs)
        self.assertIn("meridian_gateway_request_seconds_bucket", samples)

    def test_cardinality_is_bounded_by_family_not_path(self):
        for i in range(60):
            self.c.get(f"/v1/nonsense{i}/x{i}")
            self.c.get(f"/random/{i}")
        r = self.c.get("/metrics", headers={"X-Admin-Token": "metrics-admin"})
        _, samples = parse(r.text)
        series = {lab for lab, _ in samples["meridian_gateway_requests_total"]}
        self.assertLessEqual(len(series), 12, series)
        self.assertNotIn("nonsense", r.text)

    def test_no_secret_material_in_output(self):
        h = {"Authorization": f"Bearer {self.key}"}
        self.c.get("/v1/data/freshness", headers=h)
        text = self.c.get("/metrics", headers={"X-Admin-Token": "metrics-admin"}).text
        self.assertNotIn(self.key, text)
        self.assertNotIn("metrics-admin", text)

    def test_ratelimit_reservation_gauges(self):
        r = self.c.get("/metrics", headers={"X-Admin-Token": "metrics-admin"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("meridian_ratelimit_reserve_size", r.text)
        self.assertIn("meridian_pg_budget_limit", r.text)
        self.assertIn("meridian_pg_budget_open", r.text)

        self.assertIn("meridian_ratelimit_units_held", r.text)
        self.assertIn("meridian_ratelimit_bucket_count", r.text)
        self.assertIn("meridian_ratelimit_stale_purged", r.text)


if __name__ == "__main__":
    unittest.main()
