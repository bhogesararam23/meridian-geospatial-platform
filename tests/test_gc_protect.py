"""GC protect-set extraction from locator records."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.gc_protect import (  # noqa: E402
    protect_set_from_catalogue,
    protect_set_from_generation_stats,
    protect_set_from_records,
    records_from_generation_stats,
    sha_from_record,
    sha_from_text,
)


class GcProtectTest(unittest.TestCase):
    def test_key_path(self):
        sha = "a" * 64
        self.assertEqual(
            sha_from_text(f"routing/graph/{sha}.mrgpkg.json.gz"), {sha})
        self.assertEqual(
            sha_from_text(f"routing/mrgbin/{sha}.mrgbin"), {sha})
        self.assertEqual(
            sha_from_text(f"routing/alt/{sha}.mralt"), {sha})

    def test_mralt_record_protects_graph_and_sidecar(self):
        g, a = "9" * 64, "8" * 64
        rec = {"mralt": {
            "sha256": a, "graph_sha256": g,
            "key": f"routing/alt/{a}.mralt",
        }}
        self.assertEqual(sha_from_record(rec), {a, g})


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

    def test_generation_stats_package_and_mrgbin(self):
        pkg, mrg = "e" * 64, "f" * 64
        stats = {
            "package": {"key": f"routing/graph/{pkg}.mrgpkg.json.gz",
                        "sha256": pkg},
            "mrgbin": {"key": f"routing/mrgbin/{mrg}.mrgbin",
                       "sha256": mrg},
        }
        recs = records_from_generation_stats(stats)
        self.assertEqual(len(recs), 2)
        self.assertEqual(protect_set_from_generation_stats(stats), {pkg, mrg})

    def test_generation_stats_mralt(self):
        alt, graph = "7" * 64, "6" * 64
        stats = {
            "mralt": {
                "sha256": alt, "graph_sha256": graph,
                "key": f"routing/alt/{alt}.mralt",
            },
        }
        self.assertEqual(
            protect_set_from_generation_stats(stats), {alt, graph})


    def test_catalogue_protect(self):
        import json
        import tempfile
        sha = "1" * 64
        with tempfile.TemporaryDirectory() as td:
            from pathlib import Path
            p = Path(td) / "cat.json"
            p.write_text(json.dumps({
                "artifacts": [
                    {"sha256": sha, "key": f"routing/mrgbin/{sha}.mrgbin"},
                    {"sha256": "2" * 64, "retired": True},
                ],
            }), encoding="utf-8")
            self.assertEqual(protect_set_from_catalogue(p), {sha})

    def test_catalogue_protects_mrgovl_and_partition_set(self):
        import json
        import tempfile
        from pathlib import Path
        ovl = "a" * 64
        pset = "b" * 64
        part = "c" * 64
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cat.json"
            p.write_text(json.dumps({
                "artifacts": [
                    {"kind": "mrgovl", "sha256": ovl,
                     "key": f"routing/overlay/{ovl}.mrgovl.json"},
                    {"kind": "partition_set", "sha256": pset,
                     "overlay_sha256": ovl,
                     "record": {"partition_shas": [part]}},
                ],
            }), encoding="utf-8")
            got = protect_set_from_catalogue(p)
            self.assertEqual(got, {ovl, pset, part})


if __name__ == "__main__":
    unittest.main()
