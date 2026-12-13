#!/usr/bin/env python3
"""Key-shape precheck, negative cache, per-IP failed-auth throttle (#12)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway import auth  # noqa: E402

_ENV = {
    "MERIDIAN_GATEWAY_AUTH": "on",
    "MERIDIAN_ADMIN_TOKEN": "op-secret",
    "MERIDIAN_AUTH_FAIL_PER_IP_RPM": "3",
    "MERIDIAN_AUTH_NEG_TTL_S": "60",
    "MERIDIAN_AUTH_FAIL_UNDER_TEST": "1",
}

_VALID = "mrk_d_" + ("A" * 40)


class KeyShapeTest(unittest.TestCase):
    def test_issued_keys_match(self):
        raw, _ = auth.generate_key("dev")
        self.assertTrue(auth.key_shape_ok(raw))
        raw_l, _ = auth.generate_key("live")
        self.assertTrue(auth.key_shape_ok(raw_l))

    def test_rejects_garbage(self):
        for bad in ("", "Bearer x", "mrk_d_short", "mrk_x_" + "A" * 40,
                    "mrk_d_" + "A" * 20, "not-a-key"):
            self.assertFalse(auth.key_shape_ok(bad), bad)


class AuthPrecheckHttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def setUp(self):
        auth._FAIL_COUNTS.clear()
        auth._NEG_CACHE.clear()

    def test_malformed_does_not_connect(self):
        boom = MagicMock(side_effect=AssertionError("connect must not run"))
        with patch.dict(os.environ, _ENV, clear=False), \
             patch.object(self.gw, "connect", boom):
            r = self.client.get(
                "/v1/system/version",
                headers={"Authorization": "Bearer not-a-key"},
            )
        self.assertEqual(r.status_code, 401)
        boom.assert_not_called()

    def test_unknown_key_negative_cache_skips_second_connect(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = None
        with patch.dict(os.environ, _ENV, clear=False), \
             patch.object(self.gw, "connect", return_value=conn) as c:
            r1 = self.client.get(
                "/v1/system/version",
                headers={"Authorization": f"Bearer {_VALID}"},
            )
            r2 = self.client.get(
                "/v1/system/version",
                headers={"Authorization": f"Bearer {_VALID}"},
            )
        self.assertEqual(r1.status_code, 401)
        self.assertEqual(r2.status_code, 401)
        self.assertEqual(c.call_count, 1)

    def test_failed_auth_throttle(self):
        boom = MagicMock(side_effect=AssertionError("connect must not run"))
        with patch.dict(os.environ, _ENV, clear=False), \
             patch.object(self.gw, "connect", boom):
            codes = []
            for _ in range(4):
                r = self.client.get(
                    "/v1/system/version",
                    headers={"Authorization": "Bearer garbage"},
                )
                codes.append(r.status_code)
        self.assertEqual(codes[:3], [401, 401, 401])
        self.assertEqual(codes[3], 429)

    def test_xff_ignored_without_trust_proxy(self):
        self.assertEqual(
            auth.client_ip({"x-forwarded-for": "1.2.3.4"}, "10.0.0.1"),
            "10.0.0.1",
        )
        with patch.dict(os.environ, {"MERIDIAN_TRUST_PROXY": "1"}):
            self.assertEqual(
                auth.client_ip({"x-forwarded-for": "1.2.3.4, 9.9.9.9"},
                               "10.0.0.1"),
                "1.2.3.4",
            )


if __name__ == "__main__":
    unittest.main()
