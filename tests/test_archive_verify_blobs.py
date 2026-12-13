"""ArchiveStore.verify_blobs + optional Go verify_blobs parity."""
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


class ArchiveVerifyBlobsTest(unittest.TestCase):
    def test_python_batch_ok_and_fail(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            a = store.put_stream(io.BytesIO(b"vb-a"), meta={"t": 1})["sha256"]
            b = store.put_stream(io.BytesIO(b"vb-b"), meta={"t": 1})["sha256"]
            missing = "ab" + ("0" * 62)
            out = store.verify_blobs([a, b, missing])
            self.assertFalse(out["ok"])
            self.assertEqual(out["verified_count"], 2)
            self.assertEqual(out["failed_count"], 1)
            by = {r["sha256"]: r for r in out["verify_results"]}
            self.assertTrue(by[a]["ok"])
            self.assertTrue(by[b]["ok"])
            self.assertFalse(by[missing]["ok"])

    def test_cli_verify_blobs(self):
        import json
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "archive"
            store = ArchiveStore(root)
            sha = store.put_stream(io.BytesIO(b"cli-vb"), meta={"t": 1})["sha256"]
            proc = subprocess.run(
                [sys.executable, "-m", "meridian", "archive", "verify-blobs",
                 sha, "--root", str(root)],
                cwd=str(ROOT), check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT)})
            out = json.loads(proc.stdout)
            self.assertTrue(out["ok"])
            self.assertEqual(out["verified_count"], 1)

    @unittest.skipUnless(_go_bin() is not None, "meridian-acquire not built")
    def test_go_batch_matches_python(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_go_bin())
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            a = store.put_stream(io.BytesIO(b"vb-go-a"), meta={"t": 1})["sha256"]
            b = store.put_stream(io.BytesIO(b"vb-go-b"), meta={"t": 1})["sha256"]
            py = store.verify_blobs([a, b])
            go = go_worker.verify_blobs(
                archive_root=str(store.root), expected_shas=[a, b])
            self.assertTrue(py["ok"])
            self.assertTrue(go["ok"])
            self.assertEqual(py["verified_count"], go["verified_count"])
            self.assertEqual(py["failed_count"], go["failed_count"])


if __name__ == "__main__":
    unittest.main()
