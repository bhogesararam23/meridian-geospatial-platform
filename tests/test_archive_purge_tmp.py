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


if __name__ == "__main__":
    unittest.main()
