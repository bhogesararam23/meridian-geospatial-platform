"""GEO-0011 M9-N: API-key verification cache.

The cache is process-local, bounded, and drops a key the moment
revoke_key invalidates its id. It never stores the raw secret.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.gateway import auth  # noqa: E402


class AuthCacheTests(unittest.TestCase):
    def setUp(self):
        auth.cache_clear()
        self._ttl = os.environ.get("MERIDIAN_AUTH_CACHE_TTL_S")
        os.environ["MERIDIAN_AUTH_CACHE_TTL_S"] = "30"

    def tearDown(self):
        auth.cache_clear()
        if self._ttl is None:
            os.environ.pop("MERIDIAN_AUTH_CACHE_TTL_S", None)
        else:
            os.environ["MERIDIAN_AUTH_CACHE_TTL_S"] = self._ttl

    def test_put_get_and_invalidate_by_id(self):
        auth._cache_put("digest", {
            "key_id": "k1", "prefix": "mrk_d_abc", "scopes": ["map:read"],
            "revoked_at": None, "expires_at": None})
        got = auth._cache_get("digest")
        self.assertEqual(got["key_id"], "k1")
        self.assertNotIn("api_key", got)
        auth.cache_invalidate(key_id="k1")
        self.assertIsNone(auth._cache_get("digest"))

    def test_zero_ttl_disables_cache(self):
        os.environ["MERIDIAN_AUTH_CACHE_TTL_S"] = "0"
        auth._cache_put("digest", {
            "key_id": "k2", "revoked_at": None, "expires_at": None})
        self.assertIsNone(auth._cache_get("digest"))

    def test_cache_is_bounded(self):
        os.environ["MERIDIAN_AUTH_CACHE_TTL_S"] = "60"
        for i in range(auth._CACHE_MAX + 10):
            auth._cache_put(f"h{i}", {
                "key_id": f"k{i}", "revoked_at": None, "expires_at": None})
        self.assertLessEqual(len(auth._CACHE), auth._CACHE_MAX)


if __name__ == "__main__":
    unittest.main()
