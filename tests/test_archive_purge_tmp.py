"""ArchiveStore.purge_tmp removes .tmp- leftovers only."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.store import ArchiveStore  # noqa: E402
from meridian.acquire import go_worker  # noqa: E402


def _go_bin() -> Path | None:
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            return p
    return None


class ArchivePurgeTmpTest(unittest.TestCase):
    def test_purge_removes_tmp_keeps_blob(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(io.BytesIO(b"keep-me"), meta={"t": 1})
            blob = Path(put["path"])
            junk = blob.parent / (blob.name + ".tmp-deadbeef")
            junk.write_bytes(b"crash-leftover")
            dry = store.purge_tmp(dry_run=True)
            self.assertEqual(dry["tmp_found"], 1)
            self.assertEqual(dry["tmp_removed"], 0)
            self.assertTrue(junk.exists())
            live = store.purge_tmp(dry_run=False)
            self.assertEqual(live["tmp_removed"], 1)
            self.assertFalse(junk.exists())
            self.assertTrue(store.has(put["sha256"]))

    def test_incoming_crash_leftover_inventory_and_purge(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(io.BytesIO(b"kept"), meta={"t": 1})
            incoming = store.root / ".incoming-999-crash"
            incoming.write_bytes(b"interrupted-put")
            inv = store.inventory()
            self.assertFalse(inv["ok"])
            self.assertEqual(inv["incoming_leftover_count"], 1)
            self.assertTrue(any(".incoming-" in p for p in inv["incoming_leftovers"]))
            dry = store.purge_tmp(dry_run=True)
            self.assertGreaterEqual(dry["tmp_found"], 1)
            live = store.purge_tmp(dry_run=False)
            self.assertFalse(incoming.exists())
            self.assertTrue(store.has(put["sha256"]))
            inv2 = store.inventory()
            self.assertEqual(inv2.get("incoming_leftover_count"), 0)

    def test_incoming_staleness_report(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            store.put_stream(io.BytesIO(b"kept"), meta={"t": 1})
            incoming = store.root / ".incoming-stale"
            incoming.write_bytes(b"old")
            # Force mtime into the past relative to grace.
            old = 1_700_000_000.0
            os.utime(incoming, (old, old))
            rep = store.incoming_staleness_report(
                grace_s=60.0, now=old + 3600.0)
            self.assertEqual(rep["stale_count"], 1)
            self.assertEqual(rep["fresh_count"], 0)
            self.assertTrue(rep["candidates"][0]["stale"])
            fresh = store.incoming_staleness_report(
                grace_s=10_000.0, now=old + 1.0)
            self.assertEqual(fresh["stale_count"], 0)
            self.assertEqual(fresh["fresh_count"], 1)
            self.assertTrue(incoming.exists())  # report never deletes

    def test_cli_purge_tmp(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "archive"
            store = ArchiveStore(root)
            put = store.put_stream(io.BytesIO(b"cli-purge"), meta={"t": 1})
            junk = Path(put["path"]).parent / "zzzz.tmp-cli"
            junk.write_bytes(b"x")
            proc = subprocess.run(
                [sys.executable, "-m", "meridian", "archive", "purge-tmp",
                 "--root", str(root)],
                cwd=str(ROOT), check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT)})
            out = json.loads(proc.stdout)
            self.assertEqual(out["tmp_removed"], 1)
            self.assertFalse(junk.exists())


    @unittest.skipUnless(_go_bin() is not None, "meridian-acquire not built")
    def test_go_purge_matches_python(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_go_bin())
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(io.BytesIO(b"go-purge"), meta={"t": 1})
            junk = Path(put["path"]).parent / "aaaa.tmp-go"
            junk.write_bytes(b"y")
            go = go_worker.purge_tmp(archive_root=str(store.root), dry_run=False)
            self.assertTrue(go.get("ok"))
            self.assertEqual(go.get("tmp_removed"), 1)
            self.assertFalse(junk.exists())
            self.assertTrue(store.has(put["sha256"]))


if __name__ == "__main__":
    unittest.main()
