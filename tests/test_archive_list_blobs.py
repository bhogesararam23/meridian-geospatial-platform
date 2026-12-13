"""ArchiveStore.list_blobs + optional Go list_blobs parity."""
from __future__ import annotations

import io
import os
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


class ArchiveListBlobsTest(unittest.TestCase):
    def test_python_list_after_put(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            payload = b"archive-list-blobs-py"
            put = store.put_stream(io.BytesIO(payload), meta={"source": "test"})
            out = store.list_blobs()
            self.assertTrue(out["ok"])
            self.assertEqual(out["blob_count"], 1)
            self.assertEqual(out["size_bytes"], len(payload))
            self.assertEqual(out["listing"][0]["sha256"], put["sha256"])

    def test_empty_archive(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            out = store.list_blobs()
            self.assertEqual(out["blob_count"], 0)
            self.assertEqual(out["listing"], [])

    def test_cli_archive_list(self):
        import json
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "archive"
            store = ArchiveStore(root)
            store.put_stream(io.BytesIO(b"cli-list"), meta={"source": "t"})
            proc = subprocess.run(
                [sys.executable, "-m", "meridian", "archive", "list",
                 "--root", str(root)],
                cwd=str(ROOT), check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT)})
            out = json.loads(proc.stdout)
            self.assertEqual(out["blob_count"], 1)

    @unittest.skipUnless(_go_bin() is not None, "meridian-acquire not built")
    def test_go_list_matches_python(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_go_bin())
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            store = ArchiveStore(td / "archive")
            payload = b"archive-list-blobs-go-parity"
            put = store.put_stream(io.BytesIO(payload), meta={"source": "test"})
            py = store.list_blobs()
            go = go_worker.list_blobs(archive_root=str(store.root))
            self.assertEqual(py["blob_count"], go["blob_count"])
            self.assertEqual(py["size_bytes"], go["size_bytes"])
            self.assertEqual(
                {e["sha256"] for e in py["listing"]},
                {e["sha256"] for e in go["listing"]})
            self.assertIn(put["sha256"], {e["sha256"] for e in go["listing"]})


if __name__ == "__main__":
    unittest.main()
