#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import catalogue as C  # noqa: E402
from meridian.routing import partition_set_load as P  # noqa: E402


class FakeStore:
    def __init__(self, present: set[str]):
        self.present = {s.lower() for s in present}

    def has(self, sha: str) -> bool:
        return sha.lower() in self.present


class PartitionSetLoadTest(unittest.TestCase):
    def test_resolve_and_verify(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            overlay = "a" * 64
            p0 = "b" * 64
            p1 = "c" * 64
            set_sha = "d" * 64
            C.register_partition_set(
                path,
                partition_set_sha256=set_sha,
                overlay_sha256=overlay,
                partition_shas=[p0, p1],
            )
            entry = P.resolve_partition_set(path)
            self.assertIsNotNone(entry)
            dig = P.member_digests(entry)
            self.assertEqual(dig["member_count"], 2)
            ok = P.verify_members_in_store(
                entry, FakeStore({overlay, p0, p1}))
            self.assertTrue(ok["ok"])
            miss = P.verify_members_in_store(
                entry, FakeStore({overlay}))
            self.assertFalse(miss["ok"])
            self.assertEqual(sorted(miss["missing"]), sorted([p0, p1]))
            ready = P.stitch_readiness(
                path, FakeStore({overlay, p0, p1}))
            self.assertTrue(ready["ready"])
            not_ready = P.stitch_readiness(path, FakeStore({overlay}))
            self.assertFalse(not_ready["ready"])


if __name__ == "__main__":
    unittest.main()
