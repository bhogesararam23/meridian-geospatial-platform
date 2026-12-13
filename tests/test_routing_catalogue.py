"""Content-addressed routing artifact catalogue."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import catalogue as C  # noqa: E402


class RoutingCatalogueTest(unittest.TestCase):
    def test_register_and_find(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            sha = "a" * 64
            rec = {"sha256": sha, "key": f"routing/mrgbin/{sha}.mrgbin",
                   "size_bytes": 12, "mrgbin_version": "MRGBIN01"}
            C.register(path, rec, kind="mrgbin")
            found = C.find_by_sha(path, sha)
            self.assertIsNotNone(found)
            self.assertEqual(found["format"], "MRGBIN01")
            active = C.list_active(path, kind="mrgbin")
            self.assertEqual(len(active), 1)

    def test_replace_same_sha(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            sha = "b" * 64
            C.register(path, {"sha256": sha, "size_bytes": 1})
            C.register(path, {"sha256": sha, "size_bytes": 2})
            doc = C.load_catalogue(path)
            self.assertEqual(len(doc["artifacts"]), 1)
            self.assertEqual(doc["artifacts"][0]["size_bytes"], 2)

    def test_rejects_bad_sha(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            with self.assertRaises(ValueError):
                C.register(path, {"sha256": "short"})


if __name__ == "__main__":
    unittest.main()
