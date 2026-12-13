"""ArchiveStore.has + Go has_blob parity (acquire ≥0.1.9)."""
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


class ArchiveHasBlobTest(unittest.TestCase):
    def test_has_after_put(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(io.BytesIO(b"has-blob-py"), meta={"t": 1})
            self.assertTrue(store.has(put["sha256"]))
            self.assertFalse(store.has("dd" + ("0" * 62)))

    def test_cli_archive_has(self):
        import json
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "archive"
            store = ArchiveStore(root)
            put = store.put_stream(io.BytesIO(b"cli-has"), meta={"t": 1})
            proc = subprocess.run(
                [sys.executable, "-m", "meridian", "archive", "has",
                 put["sha256"], "--root", str(root)],
                cwd=str(ROOT), check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT)})
            out = json.loads(proc.stdout)
            self.assertTrue(out["exists"])
            miss = subprocess.run(
                [sys.executable, "-m", "meridian", "archive", "has",
                 "ff" + ("0" * 62), "--root", str(root)],
                cwd=str(ROOT), check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT)})
            self.assertFalse(json.loads(miss.stdout)["exists"])

    @unittest.skipUnless(_go_bin() is not None, "meridian-acquire not built")
    def test_go_has_matches_python(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_go_bin())
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(io.BytesIO(b"has-blob-go"), meta={"t": 1})
            go_hit = go_worker.has_blob(
                archive_root=str(store.root), expected_sha=put["sha256"])
            self.assertTrue(go_hit["ok"])
            self.assertTrue(go_hit["exists"])
            missing = "ee" + ("0" * 62)
            go_miss = go_worker.has_blob(
                archive_root=str(store.root), expected_sha=missing)
            self.assertTrue(go_miss["ok"])
            self.assertFalse(go_miss["exists"])
            self.assertEqual(store.has(put["sha256"]), go_hit["exists"])
            self.assertEqual(store.has(missing), go_miss["exists"])


if __name__ == "__main__":
    unittest.main()
