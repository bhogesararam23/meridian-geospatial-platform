"""ArchiveStore.stat + optional Go stat_blob parity."""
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

from meridian.archive.store import ArchiveError, ArchiveStore  # noqa: E402
from meridian.acquire import go_worker  # noqa: E402


def _go_bin() -> Path | None:
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            return p
    return None


class ArchiveStatTest(unittest.TestCase):
    def test_stat_after_put(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            payload = b"archive-stat-py"
            put = store.put_stream(io.BytesIO(payload), meta={"t": 1})
            st = store.stat(put["sha256"])
            self.assertTrue(st["ok"])
            self.assertEqual(st["size_bytes"], len(payload))
            self.assertEqual(st["sha256"], put["sha256"])

    def test_stat_missing(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            with self.assertRaises(ArchiveError):
                store.stat("ab" + ("0" * 62))

    def test_cli_archive_stat(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "archive"
            store = ArchiveStore(root)
            put = store.put_stream(io.BytesIO(b"cli-stat"), meta={"t": 1})
            proc = subprocess.run(
                [sys.executable, "-m", "meridian", "archive", "stat",
                 put["sha256"], "--root", str(root)],
                cwd=str(ROOT), check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT)})
            out = json.loads(proc.stdout)
            self.assertEqual(out["size_bytes"], 8)

    @unittest.skipUnless(_go_bin() is not None, "meridian-acquire not built")
    def test_go_stat_matches_python(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_go_bin())
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            payload = b"archive-stat-go-parity"
            put = store.put_stream(io.BytesIO(payload), meta={"t": 1})
            py = store.stat(put["sha256"])
            go = go_worker.stat_blob(
                archive_root=str(store.root), expected_sha=put["sha256"])
            self.assertEqual(py["size_bytes"], go["size_bytes"])
            self.assertEqual(py["sha256"], go["sha256"])


if __name__ == "__main__":
    unittest.main()
