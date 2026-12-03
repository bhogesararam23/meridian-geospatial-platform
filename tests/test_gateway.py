"""Gateway auth + rate-limit unit tests (M8 / GEO-0010)."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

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
        for bad in (res["api_key"][:-1] + "x", "not-a-key", ""):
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
        past = datetime.now(timezone.utc) - timedelta(hours=1)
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


if __name__ == "__main__":
    unittest.main()
