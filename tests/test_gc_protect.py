"""GC protect-set extraction from locator records."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.gc_protect import (  # noqa: E402
    protect_set_from_records, sha_from_record, sha_from_text,
)


class GcProtectTest(unittest.TestCase):
    def test_key_path(self):
        sha = "a" * 64
        self.assertEqual(
            sha_from_text(f"routing/graph/{sha}.mrgpkg.json.gz"), {sha})
        self.assertEqual(
            sha_from_text(f"routing/mrgbin/{sha}.mrgbin"), {sha})

    def test_record_nested_package(self):
        sha = "b" * 64
        rec = {"package": {"key": f"routing/graph/{sha}.mrgpkg.json.gz",
                           "sha256": sha}}
        self.assertEqual(sha_from_record(rec), {sha})

    def test_protect_union(self):
        a, b = "c" * 64, "d" * 64
        s = protect_set_from_records([
            {"sha256": a},
            {"mrgbin": {"key": f"routing/mrgbin/{b}.mrgbin"}},
        ])
        self.assertEqual(s, {a, b})


if __name__ == "__main__":
    unittest.main()
