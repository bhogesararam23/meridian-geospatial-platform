#!/usr/bin/env python3
"""GEO-0006 C: tile-build workflow tests — real Postgres, real workers,
object-store artifacts. Covers parent/child decomposition, idempotent
partition reuse, multi-worker claiming, and end-to-end PMTiles output."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from test_release_db import _seed_entity  # noqa: E402


def _make_release(conn, tmpdir):
    """Seed one entity, build a geojson release into a LocalStore."""
    from meridian.canonical.service import CanonicalService
    from meridian.release.engine import ReleaseService
    from meridian.storage import LocalStore
    svc = CanonicalService(conn, actor="test")
    svc.trusted = True
    _seed_entity(conn, svc, name="Tileville", point=(10.0, 50.0))
    store = LocalStore(Path(tmpdir) / "store")
    rs = ReleaseService(conn, actor="test/release", store=store)
    res = rs.build({}, formats=["geojson"])
    conn.commit()
    return res, store


@requires_pg
class TileJobsTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        self.rel, self.store = _make_release(self.conn, self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def _engines(self, n=2):
        from meridian.pipeline import build_engine
        return [build_engine(fresh_conn()) for _ in range(n)]

    def _run_workers(self, engines, seconds=60):
        """Run workers on threads until the queue drains, then stop.

        Each worker claims via SKIP LOCKED on its own connection —
        genuinely concurrent claims across independent engines."""
        import time as _t
        from meridian.workflow.worker import Worker
        stop = threading.Event()
        workers = [Worker(e, worker_id=f"tw{i}", lease_ttl=30.0)
                   for i, e in enumerate(engines)]

        def loop(w):
            while not stop.is_set():
                try:
                    if w.run_once() is None:
                        _t.sleep(0.2)
                except Exception:  # noqa: BLE001 — worker survives
                    _t.sleep(0.5)

        threads = [threading.Thread(target=loop, args=(w,), daemon=True)
                   for w in workers]
        for t in threads:
            t.start()
        deadline = _t.monotonic() + seconds
        try:
            while _t.monotonic() < deadline:
                open_ = self.conn.execute(
                    "SELECT count(*) FROM workflow_stages"
                    " WHERE status IN ('pending','claimed')"
                ).fetchone()[0]
                self.conn.commit()
                if open_ == 0:
                    return
                _t.sleep(0.4)
            raise AssertionError("workers did not drain within timeout")
        finally:
            stop.set()
            for t in threads:
                t.join(timeout=10)

    def _workflow_status(self, wf_id):
        return self.conn.execute(
            "SELECT status FROM workflows WHERE workflow_id=%s",
            (wf_id,)).fetchone()[0]

    def test_tile_build_end_to_end_two_workers(self):
        e1, e2 = self._engines(2)
        sub = e1.submit("tile_build",
                        {"release_key": self.rel["release_key"],
                         "matrix_ids": ["webmerc"], "zooms": [0, 1, 2],
                         "store_spec": f"local://{Path(self.tmp.name)/'store'}"},
                        idempotency_key="tb-e2e-1")
        e1.conn.commit()
        wf = sub["workflow_id"]
        # parent spawns 3 partition child workflows once tile_plan runs;
        # run workers until parent completes
        self._run_workers([e1, e2], seconds=90)
        status = self._workflow_status(wf)
        self.assertEqual(status, "completed",
                         f"tile_build workflow status={status}")
        row = self.conn.execute(
            "SELECT tileset_key, status, matrix_id, tile_count,"
            " pmtiles_locator, pmtiles_sha256 FROM tile_tilesets"
            " ORDER BY tileset_key").fetchall()
        self.assertEqual(len(row), 1)
        tkey, tstatus, mid, count, loc, sha = row[0]
        self.assertEqual(tstatus, "active")
        self.assertEqual(mid, "webmerc")
        self.assertGreater(count, 0)
        # archive exists in the configured store and verifies
        from meridian.storage import read_ref
        import hashlib
        data = read_ref(loc)
        self.assertEqual(hashlib.sha256(data).hexdigest(), sha)
        # independent decode check via pmtiles Reader
        from pmtiles.reader import MemorySource
        from pmtiles import reader as pmr
        tiles = list(pmr.all_tiles(MemorySource(data)))
        self.assertGreater(len(tiles), 0)
        man = self.conn.execute(
            "SELECT manifest FROM tile_tilesets WHERE tileset_key=%s",
            (tkey,)).fetchone()[0]
        self.assertTrue(man.get("layers"), man)

    def test_multizoom_archive_contains_every_zoom(self):
        """GEO-0011/A regression: the assemble stage must merge ALL
        zoom partitions — the old code overwrote `tiles` per part and
        the pilot archive silently shipped z8-only."""
        e1, e2 = self._engines(2)
        sub = e1.submit("tile_build",
                        {"release_key": self.rel["release_key"],
                         "matrix_ids": ["webmerc"], "zooms": [0, 1, 2],
                         "store_spec": f"local://{Path(self.tmp.name)/'store'}"},
                        idempotency_key="tb-mz-1")
        e1.conn.commit()
        self._run_workers([e1, e2], seconds=90)
        self.assertEqual(self._workflow_status(sub["workflow_id"]),
                         "completed")
        row = self.conn.execute(
            "SELECT pmtiles_locator, pmtiles_sha256, min_zoom, max_zoom"
            " FROM tile_tilesets WHERE status='active'").fetchone()
        loc, sha, mzmin, mzmax = row
        from meridian.storage import read_ref
        import hashlib
        data = read_ref(loc)
        self.assertEqual(hashlib.sha256(data).hexdigest(), sha)
        from pmtiles.reader import MemorySource
        from pmtiles import reader as pmr
        tiles = list(pmr.all_tiles(MemorySource(data)))
        self.assertGreater(len(tiles), 0)
        zooms = {t[0][0] for t in tiles}
        # the seeded point produces a tile at every requested zoom
        self.assertEqual(zooms, {0, 1, 2})
        # registry zoom bounds must match actual archive contents
        self.assertEqual((mzmin, mzmax), (0, 2))

    def test_duplicate_submission_replays(self):
        e1, _ = self._engines(2)
        inp = {"release_key": self.rel["release_key"],
               "matrix_ids": ["webmerc"], "zooms": [0],
               "store_spec": f"local://{Path(self.tmp.name)/'store'}"}
        s1 = e1.submit("tile_build", inp, idempotency_key="tb-dup")
        e1.conn.commit()
        s2 = e1.submit("tile_build", inp, idempotency_key="tb-dup")
        self.assertTrue(s2["idempotent_replay"])
        self.assertEqual(s1["workflow_id"], s2["workflow_id"])
        # conflicting input under same key must fail loudly
        from meridian.workflow.errors import WorkflowError
        with self.assertRaises(WorkflowError):
            e1.submit("tile_build",
                      {**inp, "zooms": [1]}, idempotency_key="tb-dup")

    def test_partition_reuse_after_rerun(self):
        """A second identical build must reuse content-addressed
        partition artifacts — same tileset sha, no duplicate side effects."""
        e1, e2 = self._engines(2)
        inp = {"release_key": self.rel["release_key"],
               "matrix_ids": ["webmerc"], "zooms": [0, 1],
               "store_spec": f"local://{Path(self.tmp.name)/'store'}"}
        s1 = e1.submit("tile_build", inp, idempotency_key="tb-r1")
        e1.conn.commit()
        self._run_workers([e1, e2], seconds=90)
        self.assertEqual(self._workflow_status(s1["workflow_id"]),
                         "completed")
        sha1 = self.conn.execute(
            "SELECT pmtiles_sha256 FROM tile_tilesets"
            " WHERE status='active'").fetchone()[0]
        # rebuild under a new workflow id — children replay by
        # idempotency key, parts dedup by content hash
        s2 = e1.submit("tile_build", inp, idempotency_key="tb-r2")
        e1.conn.commit()
        self._run_workers([e1, e2], seconds=90)
        self.assertEqual(self._workflow_status(s2["workflow_id"]),
                         "completed")
        rows = self.conn.execute(
            "SELECT pmtiles_sha256, status FROM tile_tilesets"
            " ORDER BY created_at").fetchall()
        self.assertTrue(all(r[0] == sha1 for r in rows),
                        "rebuild produced different archive bytes")
        # only one active tileset; prior row retired
        act = [r for r in rows if r[1] == "active"]
        self.assertEqual(len(act), 1)

    def test_rebuild_with_extra_zooms_does_not_collide(self):
        """A later build of the same release with more zooms must not
        reuse an earlier partition idempotency key whose input.build_key
        was computed from a smaller zoom set."""
        e1, e2 = self._engines(2)
        store_spec = f"local://{Path(self.tmp.name)/'store'}"
        first = {"release_key": self.rel["release_key"],
                 "matrix_ids": ["webmerc"], "zooms": [0, 1],
                 "store_spec": store_spec}
        s1 = e1.submit("tile_build", first, idempotency_key="tb-z-1")
        e1.conn.commit()
        self._run_workers([e1, e2], seconds=90)
        self.assertEqual(self._workflow_status(s1["workflow_id"]),
                         "completed")
        second = {**first, "zooms": [0, 1, 2]}
        s2 = e1.submit("tile_build", second, idempotency_key="tb-z-2")
        e1.conn.commit()
        self._run_workers([e1, e2], seconds=90)
        self.assertEqual(self._workflow_status(s2["workflow_id"]),
                         "completed")
        mz = self.conn.execute(
            "SELECT tileset_key, min_zoom, max_zoom, status FROM tile_tilesets"
            " WHERE status='active'").fetchone()
        self.assertEqual(tuple(mz[1:]), (0, 2, "active"))
        self.assertEqual(
            mz[0], f"{self.rel['release_key']}-z0-2-webmerc")
        prior = self.conn.execute(
            "SELECT tileset_key, status FROM tile_tilesets"
            " WHERE min_zoom=0 AND max_zoom=1").fetchone()
        self.assertEqual(prior[0], f"{self.rel['release_key']}-webmerc")
        self.assertEqual(prior[1], "retired")

    def test_rebuild_after_build_version_change_does_not_collide(self):
        """A later BUILD_VERSION of the same release and zoom set must
        publish under a distinct tileset_key instead of refusing the
        existing archive sha."""
        e1, e2 = self._engines(2)
        store_spec = f"local://{Path(self.tmp.name)/'store'}"
        inp = {"release_key": self.rel["release_key"],
               "matrix_ids": ["webmerc"], "zooms": [0, 1],
               "store_spec": store_spec}
        s1 = e1.submit("tile_build", inp, idempotency_key="tb-bv-1")
        e1.conn.commit()
        self._run_workers([e1, e2], seconds=90)
        self.assertEqual(self._workflow_status(s1["workflow_id"]),
                         "completed")
        default_key = f"{self.rel['release_key']}-webmerc"
        first = self.conn.execute(
            "SELECT tileset_key, pmtiles_sha256, manifest FROM tile_tilesets"
            " WHERE tileset_key=%s", (default_key,)).fetchone()
        self.assertEqual(first[0], default_key)
        self.assertEqual((first[2] or {}).get("build_version"), "1.4")
        # Simulate a tileset registered before build_version was recorded.
        self.conn.execute(
            "UPDATE tile_tilesets SET manifest = manifest - 'build_version'"
            " WHERE tileset_key=%s", (default_key,))
        self.conn.commit()
        s2 = e1.submit("tile_build", inp, idempotency_key="tb-bv-2")
        e1.conn.commit()
        self._run_workers([e1, e2], seconds=90)
        status = self._workflow_status(s2["workflow_id"])
        self.assertEqual(status, "completed",
                         f"rebuild workflow status={status}")
        active = self.conn.execute(
            "SELECT tileset_key, status, manifest FROM tile_tilesets"
            " WHERE status='active'").fetchone()
        self.assertEqual(
            active[0], f"{self.rel['release_key']}-b1.4-webmerc")
        self.assertEqual((active[2] or {}).get("build_version"), "1.4")
        prior = self.conn.execute(
            "SELECT status FROM tile_tilesets WHERE tileset_key=%s",
            (default_key,)).fetchone()
        self.assertEqual(prior[0], "retired")


if __name__ == "__main__":
    unittest.main()
