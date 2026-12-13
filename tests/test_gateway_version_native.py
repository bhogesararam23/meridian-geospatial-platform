"""Public /v1/system/version must not fork the Go worker (#67)."""
from __future__ import annotations

import os
import unittest
from unittest import mock


class GatewayVersionNativeTest(unittest.TestCase):
    def test_public_version_has_no_native_and_no_subprocess(self):
        from meridian.gateway import server

        with mock.patch("subprocess.check_output") as p_sub:
            out = server.version()
        p_sub.assert_not_called()
        self.assertEqual(out["api"], "v1")
        self.assertEqual(out["version"], server.GATEWAY_VERSION)
        self.assertNotIn("native", out)

    def test_http_version_does_not_spawn(self):
        from fastapi.testclient import TestClient
        from meridian.gateway import server

        with mock.patch.dict(os.environ, {"MERIDIAN_GATEWAY_AUTH": "off"}):
            with mock.patch("subprocess.check_output") as p_sub:
                r = TestClient(server.app).get("/v1/system/version")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("native", r.json())
        p_sub.assert_not_called()

    def test_admin_native_reads_cache_only(self):
        from meridian.gateway import server

        fake = {"ok": True, "version": "0.1.10", "ops": ["publish"]}
        with mock.patch.object(server, "native_probe_snapshot",
                               return_value=fake):
            with mock.patch("subprocess.check_output") as p_sub:
                out = server.admin_native()
        p_sub.assert_not_called()
        self.assertEqual(out["acquire"]["version"], "0.1.10")

    def test_metrics_include_cached_gauge(self):
        from unittest.mock import MagicMock
        from meridian.gateway import server

        req = MagicMock()
        req.headers.get.return_value = "secret-admin"
        with mock.patch.dict(os.environ, {"MERIDIAN_ADMIN_TOKEN": "secret-admin"}):
            with mock.patch.object(server, "native_probe_snapshot",
                                   return_value={"ok": True}):
                resp = server.metrics(req)
        self.assertEqual(resp.status_code, 200)
        body = resp.body.decode()
        self.assertRegex(body, r'meridian_native_acquire_up\{worker="\d+"\} 1')


if __name__ == "__main__":
    unittest.main()
