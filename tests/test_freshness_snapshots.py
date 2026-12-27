"""GEO-0011 M9-J: snapshot-anchored freshness + refresh_snapshot stages."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from meridian import freshness  # noqa: E402
from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402

URL = "https://download.example.org/export/all.zip"
MAN = {"dataset_id": "dsx", "requested_url": URL,
       "blob_sha256": "a" * 64, "size_bytes": 1000,
       "acquired_at": "2026-12-04T14:42:42Z"}


def probe(length=1000, lm="Fri, 04 Dec 2026 02:54:27 GMT", status=200):
    return {"http_status": status, "content_length": length,
            "last_modified": lm, "etag": None}


class ClassifyTest(unittest.TestCase):
    def test_current_when_size_equal_and_modified_before_acquisition(self):
        self.assertEqual(freshness.classify_snapshot(MAN, probe()),
                         ("current", []))

    def test_size_change_is_changed(self):
        st, why = freshness.classify_snapshot(MAN, probe(length=2000))
        self.assertEqual(st, "changed")
        self.assertIn("size 1000 -> 2000", why[0])

    def test_modified_after_acquisition_is_changed(self):
        st, why = freshness.classify_snapshot(
            MAN, probe(lm="Sat, 05 Dec 2026 01:00:00 GMT"))
        self.assertEqual(st, "changed")
        self.assertIn("after acquisition", why[0])

    def test_unknown_headers_are_not_called_changed(self):
        # no content-length and no last-modified: nothing to compare
        self.assertEqual(freshness.classify_snapshot(
            MAN, probe(length=None, lm=None))[0], "current")

    def test_errors_and_http_failures_are_unavailable(self):
        self.assertEqual(freshness.classify_snapshot(
            MAN, {"error": "ConnectError: x"})[0], "unavailable")
        self.assertEqual(freshness.classify_snapshot(
            MAN, probe(status=404))[0], "unavailable")


class ArchivedSnapshotsTest(unittest.TestCase):
    def test_latest_per_dataset_url_and_malformed_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "manifests"
            md.mkdir()
            old = dict(MAN, acquired_at="2026-01-01T00:00:00Z",
                       blob_sha256="b" * 64)
            (md / "a.json").write_text(json.dumps(old))
            (md / "b.json").write_text(json.dumps(MAN))
            (md / "bad.json").write_text("{not json")
            (md / "nosha.json").write_text(json.dumps(
                {"dataset_id": "x", "requested_url": "u"}))
            got = freshness.archived_snapshots(d)
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0]["blob_sha256"], "a" * 64)
            self.assertEqual(freshness.archived_snapshots(d + "/nope"), [])

    def test_ogc_manifest_blob_and_source_url_are_visible(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "manifests"
            md.mkdir()
            ogc = {
                "dataset_id": "pdok-bgt",
                "source_url": "https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/pand/items?f=json",
                "acquired_at": "2026-12-27T00:02:37Z",
                "blob": {"sha256": "c" * 64, "size_bytes": 117993},
                "raw_response_bytes": 118870,
            }
            (md / "ogc.json").write_text(json.dumps(ogc), encoding="utf-8")
            (md / "incomplete.json").write_text(json.dumps({
                "dataset_id": "pdok-bgt",
                "source_url": "https://api.pdok.nl/kadaster/bgt/ogc/v1",
            }), encoding="utf-8")
            got = freshness.archived_snapshots(d)
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0]["dataset_id"], "pdok-bgt")
            self.assertEqual(got[0]["blob_sha256"], "c" * 64)
            self.assertEqual(got[0]["size_bytes"], 118870)
            self.assertTrue(got[0]["requested_url"].startswith(
                "https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/pand/items"))


@requires_pg
class CheckAndPlanTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.conn.execute("INSERT INTO sources (source_id, record) VALUES"
                          " ('src-x','{}') ON CONFLICT DO NOTHING")
        self.conn.execute(
            "INSERT INTO datasets (dataset_id, provider_id, record) VALUES"
            " ('dsx','src-x','{}'::jsonb) ON CONFLICT DO NOTHING")
        self.conn.commit()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        md = Path(self.tmp.name) / "manifests"
        md.mkdir()
        (md / "m.json").write_text(json.dumps(MAN))

    def tearDown(self):
        self.conn.close()

    def _check(self, **kw):
        return freshness.check_snapshots(
            self.conn, self.tmp.name,
            opener=lambda url, t: probe(**kw))

    def test_current_snapshot_has_no_actions(self):
        res = self._check()
        self.assertEqual(res[0]["status"], "current")
        plan = freshness.rebuild_plan(self.conn)
        self.assertEqual(plan["changed"], 0)
        self.assertNotIn("actions", plan["items"][0])

    def test_changed_snapshot_yields_gated_plan(self):
        res = self._check(length=5000)
        self.assertEqual(res[0]["status"], "changed")
        plan = freshness.rebuild_plan(self.conn)
        self.assertEqual(plan["changed"], 1)
        steps = {a["step"]: a["automated"]
                 for a in plan["items"][0]["actions"]}
        self.assertTrue(steps["refresh_snapshot"])
        # publication-affecting steps are NEVER automated
        self.assertFalse(steps["promote_regions"])
        self.assertFalse(steps["build_release_and_search"])

    def test_plan_uses_latest_check_only(self):
        self._check(length=5000)               # changed
        self._check()                           # back to current
        self.assertEqual(freshness.rebuild_plan(self.conn)["changed"], 0)

    def test_unavailable_is_recorded_not_hidden(self):
        res = freshness.check_snapshots(
            self.conn, self.tmp.name,
            opener=lambda u, t: {"error": "ConnectError: boom"})
        self.assertEqual(res[0]["status"], "unavailable")
        row = self.conn.execute(
            "SELECT status, detail FROM snapshot_checks").fetchone()
        self.assertEqual(row, ("unavailable", "ConnectError: boom"))


@requires_pg
class RefreshStagesTest(unittest.TestCase):
    """refresh_stage / refresh_reconcile against a real archive + DB."""

    def setUp(self):
        import zipfile
        from meridian.archive.store import ArchiveStore
        from test_geonames_bulk import _feature
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.conn.execute("INSERT INTO sources (source_id, record) VALUES"
                          " ('src-gn','{}') ON CONFLICT DO NOTHING")
        self.conn.execute(
            "INSERT INTO datasets (dataset_id, provider_id, record) VALUES"
            " ('geonames','src-gn','{}'::jsonb) ON CONFLICT DO NOTHING")
        self.conn.commit()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        z = Path(self.tmp.name) / "all.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("allCountries.txt", "\n".join(
                _feature(i, f"P{i}", 46 + i / 100, 8) for i in range(1, 8))
                + "\n")
        self.store = ArchiveStore(Path(self.tmp.name) / "arch")
        self.sha = self.store.put_file(z)["sha256"]

    def tearDown(self):
        self.conn.close()

    def _ctx(self, prior, **inp):
        base = {"dataset_id": "geonames", "kind": "features",
                "archive_root": str(Path(self.tmp.name) / "arch"),
                "batch_size": 3}
        base.update(inp)
        return SimpleNamespace(conn=self.conn, input=base,
                               prior_outputs=prior)

    def test_stage_then_reconcile_features(self):
        from meridian.ingest import refresh
        with mock.patch("meridian.acquire.engine.load_card",
                        return_value={"licence_domain": "open"}):
            out = refresh.refresh_stage(self._ctx(
                {"acquire": {"snapshot_sha256": self.sha}}))
        self.assertEqual(out["status"], "completed")
        self.assertEqual(out["rows_inserted"], 7)
        rec = refresh.refresh_reconcile(self._ctx({"stage": out}))
        self.assertTrue(rec["ok"])
        self.assertEqual(rec["features_in_table"], 7)

    def test_missing_acquire_output_and_bad_kind_are_permanent(self):
        from meridian.ingest import refresh
        from meridian.workflow.errors import PermanentError
        with self.assertRaises(PermanentError):
            refresh.refresh_stage(self._ctx({}))
        with mock.patch("meridian.acquire.engine.load_card",
                        return_value={"licence_domain": "open"}):
            with self.assertRaises(PermanentError):
                refresh.refresh_stage(self._ctx(
                    {"acquire": {"snapshot_sha256": self.sha}},
                    kind="nonsense"))

    def test_alt_reconcile_requires_feature_snapshot(self):
        from meridian.ingest import refresh
        from meridian.workflow.errors import PermanentError
        with self.assertRaises(PermanentError):
            refresh.refresh_reconcile(self._ctx(
                {"stage": {"status": "completed",
                           "snapshot_sha256": self.sha}},
                kind="alt_names"))

    def test_pipeline_is_registered(self):
        from meridian.pipeline import build_engine
        eng = build_engine(self.conn)
        sub = eng.submit("refresh_snapshot", {"dataset_id": "geonames"},
                         idempotency_key="t-refresh-1")
        self.assertEqual(sub["stages"],
                         ["acquire", "stage", "reconcile", "coverage"])

    def test_coverage_skipped_without_flag(self):
        from meridian.ingest import refresh
        out = refresh.refresh_coverage(self._ctx(
            {"reconcile": {"ok": True},
             "stage": {"snapshot_sha256": self.sha}}))
        self.assertTrue(out.get("skipped"))

    def test_coverage_build_staged_when_flagged(self):
        from meridian.ingest import refresh
        with mock.patch("meridian.acquire.engine.load_card",
                        return_value={"licence_domain": "open"}):
            stage = refresh.refresh_stage(self._ctx(
                {"acquire": {"snapshot_sha256": self.sha}}))
        rec = refresh.refresh_reconcile(self._ctx({"stage": stage}))
        cov = refresh.refresh_coverage(self._ctx(
            {"stage": stage, "reconcile": rec}, update_coverage=True))
        self.assertFalse(cov.get("skipped"))
        self.assertEqual(cov.get("layer"), "staged")
        self.assertGreaterEqual(cov.get("cells_at_base", 0), 1)


if __name__ == "__main__":
    unittest.main()
