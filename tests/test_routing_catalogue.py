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

    def test_register_mrgovl_and_partition_set(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            ovl = "c" * 64
            C.register(
                path,
                {"sha256": ovl, "key": f"routing/overlay/{ovl}.mrgovl.json",
                 "size_bytes": 807090, "format": "MRGOVL01"},
                kind="mrgovl",
            )
            pset = "d" * 64
            part_a = "e" * 64
            entry = C.register_partition_set(
                path,
                partition_set_sha256=pset,
                overlay_sha256=ovl,
                partition_shas=[part_a],
                key=f"routing/partition_set/{pset}.json",
            )
            self.assertEqual(entry["kind"], "partition_set")
            self.assertEqual(entry["overlay_sha256"], ovl)
            active_ovl = C.list_active(path, kind="mrgovl")
            active_set = C.list_active(path, kind="partition_set")
            self.assertEqual(len(active_ovl), 1)
            self.assertEqual(len(active_set), 1)

    def test_register_mralt(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            gsha = "1" * 64
            asha = "2" * 64
            entry = C.register_mralt(
                path, sha256=asha, graph_sha256=gsha,
                key=f"routing/alt/{asha}.mralt", size_bytes=99, landmarks=8)
            self.assertEqual(entry["kind"], "mralt")
            self.assertEqual(entry["format"], "MRALT01")
            self.assertEqual(entry["graph_sha256"], gsha)
            self.assertEqual(len(C.list_active(path, kind="mralt")), 1)
            found = C.find_mralt_for_graph(path, gsha)
            self.assertIsNotNone(found)
            self.assertEqual(found["sha256"], asha)
            self.assertIsNone(C.find_mralt_for_graph(path, "9" * 64))
            C.register_mralt(
                path, sha256="3" * 64, graph_sha256=gsha,
                generation_id="gen-a", landmarks=4)
            by_gen = C.find_mralt_for_graph(path, gsha, generation_id="gen-a")
            self.assertIsNotNone(by_gen)
            self.assertEqual(by_gen["generation_id"], "gen-a")
            self.assertIsNone(
                C.find_mralt_for_graph(path, gsha, generation_id="missing"))

    def test_retire_pin_and_audit(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            sha = "f" * 64
            C.register(path, {
                "sha256": sha, "generation_id": "g1", "size_bytes": 9,
            }, kind="mrgbin")
            pinned = C.pin_generation(path, "g1", kind="mrgbin")
            self.assertIsNotNone(pinned)
            self.assertEqual(pinned["sha256"], sha)
            C.retire(path, sha, reason="superseded")
            self.assertEqual(C.list_active(path, kind="mrgbin"), [])
            self.assertIsNone(C.pin_generation(path, "g1"))
            audit = C.audit_catalogue(path, known_shas={sha})
            self.assertTrue(audit["ok"])
            self.assertEqual(audit["retired"], 1)
            self.assertEqual(audit["active"], 0)
            missing = C.audit_catalogue(path, known_shas=set())
            self.assertEqual(missing["missing_blobs"], [sha])

    def test_verify_against_store(self):
        class FakeStore:
            def __init__(self, present):
                self.present = {s.lower() for s in present}

            def has(self, sha):
                return sha.lower() in self.present

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            gsha = "1" * 64
            asha = "2" * 64
            C.register_mralt(
                path, sha256=asha, graph_sha256=gsha, landmarks=2)
            # Only sidecar present — graph link missing
            rep = C.verify_against_store(path, FakeStore({asha}))
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["missing_active_blobs"], [])
            self.assertEqual(len(rep["missing_link_blobs"]), 1)
            ok = C.verify_against_store(path, FakeStore({asha, gsha}))
            self.assertTrue(ok["ok"])
            self.assertEqual(ok["missing_link_blobs"], [])

    def test_store_orphans_vs_catalogue(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            kept = "a" * 64
            orphan = "b" * 64
            C.register(path, {"sha256": kept, "key": "routing/graph/" + kept})
            rep = C.store_orphans_vs_catalogue(path, [kept, orphan, "short"])
            self.assertEqual(rep["orphan_count"], 1)
            self.assertEqual(rep["orphans"], [orphan])
            self.assertIn(kept, C.catalogue_digest_set(path))

    def test_verify_catalogue_content_rehash(self):
        class FakeStore:
            def __init__(self, present, *, mismatch=None):
                self.present = {s.lower() for s in present}
                self.mismatch = set(mismatch or [])

            def has(self, sha):
                return sha.lower() in self.present

            def verify_blobs(self, shas):
                results = []
                fail = 0
                ok_n = 0
                for s in shas:
                    if s.lower() in self.mismatch:
                        results.append({
                            "sha256": s, "ok": False,
                            "error": "blob digest mismatch"})
                        fail += 1
                    else:
                        results.append({"sha256": s, "ok": True})
                        ok_n += 1
                return {
                    "ok": fail == 0,
                    "verified_count": ok_n,
                    "failed_count": fail,
                    "verify_results": results,
                }

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cat.json"
            sha = "c" * 64
            C.register(path, {"sha256": sha, "key": "routing/graph/" + sha})
            ok = C.verify_catalogue_content(
                path, FakeStore({sha}), sample_limit=8)
            self.assertTrue(ok["ok"])
            self.assertEqual(ok["content_sample_size"], 1)
            self.assertTrue(ok["content_verify"]["ok"])
            bad = C.verify_catalogue_content(
                path, FakeStore({sha}, mismatch={sha}), sample_limit=8)
            self.assertFalse(bad["ok"])
            self.assertEqual(bad["content_verify"]["failed_count"], 1)


if __name__ == "__main__":
    unittest.main()

