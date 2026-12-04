"""GEO-0011: large releases keep a COMPACT manifest in the DB row (the
full manifest stays the content-addressed artifact). Regression for
"total size of jsonb object elements exceeds the maximum of 268435455
bytes" at 114,631 entities."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from test_search_db import _seed_rich_entity, _build_release  # noqa: E402


@requires_pg
class CompactManifestTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        self.csvc = CanonicalService(self.conn, actor="t")
        self.csvc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for nm, cc, pt in [("Zurich", "CH", (8.54, 47.37)),
                           ("Bern", "CH", (7.45, 46.95)),
                           ("Tokyo", "JP", (139.69, 35.69))]:
            _seed_rich_entity(self.conn, self.csvc, name=nm, cls="city",
                              point=pt, extra_asserts={
                                  "country_code": cc, "feature_class": "P",
                                  "feature_code": "PPL", "population": 5,
                                  "alt_names": [{"name": nm + "x",
                                                 "lang": "de"}]})
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def _db_manifest(self, rid):
        return self.conn.execute(
            "SELECT manifest, manifest_sha256 FROM releases WHERE"
            " release_id=%s", (rid,)).fetchone()

    def test_small_release_unchanged_inline(self):
        rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        m, _ = self._db_manifest(rel["release_id"])
        self.assertNotIn("manifest_storage", m)
        eid = next(iter(m["canonical_state"]))
        self.assertIsInstance(m["canonical_state"][eid]["assertions"], list)

    def test_over_threshold_stores_compact_manifest_with_artifact_ref(self):
        with mock.patch.dict(os.environ, {
                "MERIDIAN_RELEASE_INLINE_MANIFEST_MAX": "1"}):
            rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        m, sha = self._db_manifest(rel["release_id"])
        ms = m["manifest_storage"]
        self.assertEqual(ms["mode"], "artifact")
        self.assertEqual(ms["sha256"], sha)
        self.assertEqual(len(m["canonical_state"]), 3)
        eid = next(iter(m["canonical_state"]))
        st = m["canonical_state"][eid]
        self.assertIsInstance(st["assertions"], int)         # count only
        self.assertTrue(st["geometry_versions"][0]["geometry_version_id"])
        self.assertEqual(m["provenance"], {})
        # the artifact is the FULL manifest and hashes to the identity
        import hashlib
        from meridian.storage import read_ref
        raw = read_ref(ms["locator"])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), sha)
        full = json.loads(raw)
        self.assertIsInstance(
            full["canonical_state"][eid]["assertions"], list)
        self.assertGreater(len(full["provenance"]), 0)
        self.assertEqual(ms["provenance_entities"], len(full["provenance"]))
        # DB row is materially smaller than the artifact
        self.assertLess(len(json.dumps(m)), len(raw))

    def test_compact_release_still_activates_and_feeds_search(self):
        from meridian.release.engine import ReleaseService
        from meridian.search.service import SearchService
        with mock.patch.dict(os.environ, {
                "MERIDIAN_RELEASE_INLINE_MANIFEST_MAX": "1"}):
            rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        ReleaseService(self.conn, actor="t").activate(
            rel["release_id"], reason="compact test")
        self.conn.commit()
        s = SearchService(self.conn)
        gid = s.start_generation(rel["release_id"], scope="ch",
                                 countries=["CH"])
        self.conn.commit()
        s.build_generation(gid)
        s.validate_generation(gid)
        s.activate_generation(gid)
        self.assertEqual(s.search("Bern")["results"][0]["name"], "Bern")
        self.assertEqual(s.search("Tokyo")["results"], [])    # JP not in ch

    def test_unfittable_manifest_fails_with_clear_error(self):
        from meridian.release import engine
        with mock.patch.dict(os.environ, {
                "MERIDIAN_RELEASE_INLINE_MANIFEST_MAX": "1"}), \
                mock.patch.object(engine, "JSONB_HARD_CAP", 10):
            with self.assertRaises(engine.ReleaseError) as cm:
                _build_release(self.conn, self.tmp.name)
        self.assertIn("partition the release", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
