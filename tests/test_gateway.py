"""Gateway auth + rate-limit unit tests (M8 / GEO-0010)."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, UTC

from db_util import fresh_conn, requires_pg


@requires_pg
class ApiKeyDBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()
        from db_util import truncate_canonical
        truncate_canonical(cls.conn)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def test_create_verify_list_revoke(self):
        from meridian.gateway import auth
        c = self.conn
        res = auth.create_key(c, actor="tester", label="t1",
                              scopes=["map:read", "search:read"],
                              environment="dev", rate_limit_rpm=60)
        self.assertTrue(res["api_key"].startswith("mrk_d_"))
        info = auth.verify_key(c, res["api_key"])
        self.assertEqual(info["key_id"], res["key_id"])
        self.assertEqual(sorted(info["scopes"]),
                         ["map:read", "search:read"])
        # wrong key / malformed / missing all rejected
        # corrupt the LAST character to something guaranteed to differ — a
        # fixed replacement ("x") equals the real key whenever the random key
        # already ends in it (~1 run in 64: the long-standing intermittent flake)
        tampered = res["api_key"][:-1] + ("y" if res["api_key"][-1] == "x" else "x")
        self.assertNotEqual(tampered, res["api_key"])
        for bad in (tampered, "not-a-key", ""):
            with self.assertRaises(auth.AuthError):
                auth.verify_key(c, bad)
        keys = auth.list_keys(c)
        self.assertEqual(len(keys), 1)
        self.assertNotIn("api_key", keys[0])
        # revoke -> verify raises 403
        auth.revoke_key(c, res["key_id"], "tester")
        with self.assertRaises(auth.AuthError) as cm:
            auth.verify_key(c, res["api_key"])
        self.assertEqual(cm.exception.status, 403)

    def test_expired_key_rejected(self):
        from meridian.gateway import auth
        past = datetime.now(UTC) - timedelta(hours=1)
        res = auth.create_key(self.conn, actor="tester", label="exp",
                              scopes=["map:read"], environment="dev",
                              rate_limit_rpm=60, expires_at=past)
        with self.assertRaises(auth.AuthError) as cm:
            auth.verify_key(self.conn, res["api_key"])
        self.assertEqual(cm.exception.status, 403)

    def test_scope_check(self):
        from meridian.gateway import auth
        key = {"scopes": ["map:read"]}
        auth.check_scope(key, "tiles")          # ok
        with self.assertRaises(auth.AuthError):
            auth.check_scope(key, "search")     # search:read missing
        # family without a mapped scope passes
        auth.check_scope(key, "other")

    def test_bad_scope_rejected(self):
        from meridian.gateway import auth
        with self.assertRaises(ValueError):
            auth.create_key(self.conn, actor="t", scopes=["bogus"],
                            environment="dev")

    def test_generate_key_shapes(self):
        from meridian.gateway import auth
        raw, prefix = auth.generate_key("live")
        self.assertTrue(raw.startswith("mrk_l_"))
        self.assertTrue(prefix.startswith("mrk_l_"))
        self.assertNotEqual(raw, prefix)
        raw2, _ = auth.generate_key("live")
        self.assertNotEqual(raw, raw2)


@requires_pg
class RateLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()
        cls.conn.execute("DELETE FROM api_rate_counters")
        cls.conn.commit()

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def test_window_allows_then_denies(self):
        from meridian.gateway import ratelimit
        c = self.conn
        # needs a real api_keys row (FK)
        from meridian.gateway import auth
        res = auth.create_key(c, actor="rl", scopes=["map:read"],
                              environment="dev", rate_limit_rpm=2)
        kid = res["key_id"]
        results = [ratelimit.check_and_increment(c, kid, "tiles", 2)
                   for _ in range(3)]
        self.assertEqual([r[0] for r in results], [True, True, False])
        self.assertGreater(results[2][2], 0)   # retry_after > 0

    def test_usage_summary_shape(self):
        from meridian.gateway import ratelimit
        from meridian.gateway import auth
        res = auth.create_key(self.conn, actor="u", scopes=["map:read"],
                              environment="dev", rate_limit_rpm=10)
        ratelimit.record_usage(
            self.conn, key_id=res["key_id"], key_prefix=res["prefix"],
            family="tiles", method="GET", path="/v1/tiles/x", status=200,
            duration_ms=12)
        self.conn.commit()
        s = ratelimit.usage_summary(self.conn, since_hours=1)
        fams = {f["family"]: f for f in s["by_family"]}
        self.assertIn("tiles", fams)
        self.assertEqual(fams["tiles"]["requests"], 1)


@requires_pg
class GatewayHardeningTests(unittest.TestCase):
    """Scope enforcement, body limits, streaming, retention — via
    FastAPI TestClient against the real app + scratch DB."""

    @classmethod
    def setUpClass(cls):
        import os
        # force, not setdefault: a deployed env may already define a
        # different token and the admin-gate test must be deterministic
        os.environ["MERIDIAN_ADMIN_TOKEN"] = "test-admin"
        from meridian.gateway import server
        from fastapi.testclient import TestClient
        cls.server = server
        cls.client = TestClient(server.app)
        cls.conn = fresh_conn()
        from db_util import truncate_canonical
        truncate_canonical(cls.conn)
        from meridian.gateway import auth
        cls.full = auth.create_key(
            cls.conn, actor="t", scopes=list(auth.SCOPES),
            environment="dev", rate_limit_rpm=10000)["api_key"]
        cls.nomap = auth.create_key(
            cls.conn, actor="t", scopes=["search:read"],
            environment="dev", rate_limit_rpm=10000)["api_key"]

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def _h(self, key=None, admin=False):
        h = {}
        if key:
            h["Authorization"] = f"Bearer {key}"
        if admin:
            h["X-Admin-Token"] = "test-admin"
        return h

    def test_system_health_200(self):
        # regression: get_client import was dropped in the streaming
        # rewrite -> NameError -> sanitized 500 (found in deploy smoke)
        r = self.client.get("/v1/system/health",
                            headers=self._h(self.full))
        self.assertEqual(r.status_code, 200)
        self.assertIn("services", r.json())

    def test_no_key_401(self):
        r = self.client.get("/v1/search?q=x")
        self.assertEqual(r.status_code, 401)

    def test_indexes_requires_search_scope(self):
        # full-scope key passes scope check (upstream may 503, not 403)
        r = self.client.get("/v1/indexes/active",
                            headers=self._h(self.full))
        self.assertNotIn(r.status_code, (401, 403))
        # map-only key lacks search:read -> 403
        from meridian.gateway import auth
        maponly = auth.create_key(
            self.conn, actor="t", scopes=["map:read"],
            environment="dev", rate_limit_rpm=100)["api_key"]
        r = self.client.get("/v1/indexes/active",
                            headers=self._h(maponly))
        self.assertEqual(r.status_code, 403)

    def test_styles_requires_map_scope(self):
        r = self.client.get("/v1/styles", headers=self._h(self.nomap))
        self.assertEqual(r.status_code, 403)
        r = self.client.get("/v1/styles", headers=self._h(self.full))
        self.assertEqual(r.status_code, 200)

    def test_revoked_key_rejected(self):
        from meridian.gateway import auth
        res = auth.create_key(self.conn, actor="t",
                              scopes=["map:read"], environment="dev",
                              rate_limit_rpm=10)
        auth.revoke_key(self.conn, res["key_id"], "t")
        r = self.client.get("/v1/tiles", headers=self._h(res["api_key"]))
        self.assertEqual(r.status_code, 403)

    def test_raster_cache_stats_admin_gated(self):
        r = self.client.get("/v1/raster/cache",
                            headers=self._h(self.full))
        self.assertEqual(r.status_code, 401)   # no admin token
        r = self.client.get("/v1/raster/cache",
                            headers=self._h(self.full, admin=True))
        self.assertNotEqual(r.status_code, 401)
        self.assertNotEqual(r.status_code, 403)  # proxied or 503

    def test_body_limit_413(self):
        old = self.server.MAX_BODY_BYTES
        self.server.MAX_BODY_BYTES = 64
        try:
            r = self.client.post(
                "/v1/routing/route",
                content=b"x" * 500,
                headers={**self._h(self.full),
                         "content-type": "application/json"})
            self.assertEqual(r.status_code, 413)
            self.assertEqual(r.json()["error"]["code"],
                             "payload_too_large")
        finally:
            self.server.MAX_BODY_BYTES = old

    def test_body_under_limit_passes_gate(self):
        old = self.server.MAX_BODY_BYTES
        self.server.MAX_BODY_BYTES = 64
        try:
            r = self.client.post(
                "/v1/routing/route", content=b"{}",
                headers={**self._h(self.full),
                         "content-type": "application/json"})
            self.assertNotEqual(r.status_code, 413)
        finally:
            self.server.MAX_BODY_BYTES = old

    def test_proxy_streams_and_preserves_headers(self):
        import asyncio
        import httpx
        from meridian.gateway import proxy
        chunks = [b"chunk-%d;" % i for i in range(10)]

        async def handler(request):
            return httpx.Response(
                200, headers={"content-type": "application/octet-stream",
                              "etag": '"abc"',
                              "accept-ranges": "bytes",
                              "content-length": "70"},
                content=b"".join(chunks))

        old = proxy._client
        proxy._client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler))
        try:
            async def go():
                s = await proxy.open_request(
                    "GET", "/v1/tiles/foo/archive.pmtiles", "",
                    {}, b"", "rid-t")
                out = b""
                async for c in s.aiter():
                    out += c
                return s, out
            s, out = asyncio.run(go())
            self.assertEqual(out, b"".join(chunks))
            self.assertEqual(s.status, 200)
            self.assertEqual(s.headers["etag"], '"abc"')
            self.assertEqual(s.headers["accept-ranges"], "bytes")
            self.assertEqual(s.headers["content-length"], "70")
        finally:
            proxy._client = old

    def test_raster_tiles_get_big_read_timeout(self):
        """Raster tile renders are CPU-heavy on cold cache; they must
        get the 120s upstream timeout, not the 30s default — GEO-0011
        workstream F: cold-cache bursts were surfacing as gateway 503s
        at the read timeout."""
        import asyncio
        import httpx
        from meridian.gateway import proxy

        seen = {}

        async def handler(request):
            seen["timeout"] = dict(request.extensions["timeout"])
            return httpx.Response(200, content=b"\x89PNGfake")

        old = proxy._client
        proxy._client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler))
        try:
            async def go(path):
                s = await proxy.open_request(
                    "GET", path, "", {}, b"", "rid-t")
                async for _ in s.aiter():
                    pass
            asyncio.run(go("/v1/raster/tilesets/s2/10/1/2.png"))
            self.assertEqual(seen["timeout"]["read"], 120.0)
            asyncio.run(go("/v1/raster/assets"))
            self.assertEqual(seen["timeout"]["read"], 30.0)
        finally:
            proxy._client = old

    def test_range_request_forwarded(self):
        import asyncio
        import httpx
        from meridian.gateway import proxy
        seen = {}

        async def handler(request):
            seen["range"] = request.headers.get("range")
            return httpx.Response(
                206, content=b"partial",
                headers={"content-range": "bytes 0-6/100"})

        old = proxy._client
        proxy._client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler))
        try:
            async def go():
                s = await proxy.open_request(
                    "GET", "/v1/tiles/foo/archive.pmtiles", "",
                    {"range": "bytes=0-6"}, b"", "rid-t")
                out = b""
                async for c in s.aiter():
                    out += c
                return s.status, out
            status, out = asyncio.run(go())
            self.assertEqual(status, 206)
            self.assertEqual(out, b"partial")
            self.assertEqual(seen["range"], "bytes=0-6")
        finally:
            proxy._client = old

    def test_coverage_endpoint_shape(self):
        """GEO-0011 B: /v1/data/coverage reports per-family coverage;
        empty DB still yields the full shape with empty/null families."""
        from meridian.gateway import catalogue
        cov = catalogue.coverage(self.conn)
        self.assertEqual(set(cov), {
            "vector_tiles", "raster_tiles", "routing", "search",
            "states_vocabulary", "dimensions", "known_gaps", "freshness",
        })
        self.assertEqual(cov["vector_tiles"], [])
        self.assertIsNone(cov["routing"])
        self.assertIsNone(cov["search"])
        self.assertEqual(
            cov["dimensions"]["streets_and_addresses"]["state"], "unavailable")
        self.assertEqual(cov["freshness"]["snapshots"]["status"], "unknown")

    def test_coverage_cells_and_attribution_endpoints(self):
        """GEO-0011 M9-D: measured coverage endpoints — scope, shape and
        input validation (empty index still answers honestly)."""
        # no key -> 401; key without data:read -> 403
        self.assertEqual(self.client.get(
            "/v1/data/coverage/cells").status_code, 401)
        self.assertEqual(self.client.get(
            "/v1/data/coverage/cells",
            headers=self._h(self.nomap)).status_code, 403)
        r = self.client.get("/v1/data/coverage/cells?zoom=4",
                            headers=self._h(self.full))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["zoom"], 4)
        self.assertEqual(body["cells"], [])
        self.assertEqual(body["summary"]["cells"], 0)
        r = self.client.get("/v1/data/coverage/attribution?zoom=6",
                            headers=self._h(self.full))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["countries"], [])
        # validation errors are 400, not 500
        # (grid/gaps shipped in 872e7a2 with HTTPException never imported:
        # every validation error was a 500 — regression-guarded here)
        for url in ("/v1/data/coverage/cells?zoom=99",
                    "/v1/data/coverage/cells?bbox=10,0,5,1",
                    "/v1/data/coverage/attribution?zoom=99",
                    "/v1/data/coverage/grid?zoom=99",
                    "/v1/data/coverage/gaps?bbox=1,2,3,4&zoom=99"):
            self.assertEqual(self.client.get(
                url, headers=self._h(self.full)).status_code, 400, url)

    def test_usage_prune_dry_run_and_real(self):
        from meridian.gateway import ratelimit, auth
        c = self.conn
        res = auth.create_key(c, actor="t", scopes=["map:read"],
                              environment="dev", rate_limit_rpm=10)
        ratelimit.record_usage(
            c, key_id=res["key_id"], key_prefix=res["prefix"],
            family="tiles", method="GET", path="/v1/tiles/x",
            status=200, duration_ms=1)
        c.commit()
        c.execute("UPDATE api_usage_events SET ts ="
                  " clock_timestamp() - interval '40 days'")
        c.commit()
        dry = ratelimit.prune_usage(c, days=30, dry_run=True)
        self.assertGreaterEqual(dry["usage_events"], 1)
        n = c.execute("SELECT count(*) FROM api_usage_events"
                      ).fetchone()[0]
        self.assertGreaterEqual(n, 1)
        real = ratelimit.prune_usage(c, days=30)
        self.assertGreaterEqual(real["usage_events"], 1)
        n2 = c.execute(
            "SELECT count(*) FROM api_usage_events WHERE ts >"
            " clock_timestamp() - interval '30 days'").fetchone()[0]
        self.assertEqual(n2, 0)
        self.assertIsNotNone(auth.verify_key(c, res["api_key"]))


if __name__ == "__main__":
    unittest.main()

