"""Gateway /v1/system/version optional native acquire probe."""
from __future__ import annotations

import unittest
from unittest import mock


class GatewayVersionNativeTest(unittest.TestCase):
    def test_native_acquire_when_probe_ok(self):
        from meridian.gateway import server

        fake = {"ok": True, "version": "0.1.10",
                "ops": ["publish", "check_url", "hash_file", "head_url",
                        "verify_blob", "verify_blobs", "stat_blob", "has_blob",
                        "purge_tmp", "list_blobs", "inventory_blobs"]}
        with mock.patch("meridian.acquire.go_worker.probe_health",
                        return_value=fake):
            out = server.version()
        self.assertEqual(out["api"], "v1")
        self.assertEqual(out["native"]["acquire"]["version"], "0.1.10")
        self.assertIn("purge_tmp", out["native"]["acquire"]["ops"])

    def test_native_empty_when_probe_none(self):
        from meridian.gateway import server

        with mock.patch("meridian.acquire.go_worker.probe_health",
                        return_value=None):
            out = server.version()
        self.assertEqual(out["native"], {})


if __name__ == "__main__":
    unittest.main()
