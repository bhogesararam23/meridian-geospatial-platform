"""ArchiveStore.inventory — fast ledger↔disk classification (no re-hash)."""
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


class ArchiveInventoryTest(unittest.TestCase):
    def test_clean_after_put(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            store.put_stream(io.BytesIO(b"inventory-clean"), meta={"t": 1})
            inv = store.inventory()
            self.assertTrue(inv["ok"])
            self.assertEqual(inv["ledger_blob_count"], 1)
            self.assertEqual(inv["disk_blob_count"], 1)
            self.assertEqual(inv["missing_count"], 0)
            self.assertEqual(inv["unreferenced_count"], 0)
            self.assertEqual(inv["tmp_leftover_count"], 0)

    def test_detects_unreferenced_blob(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(io.BytesIO(b"keep"), meta={"t": 1})
            # Plant an orphan blob without a ledger entry.
            orphan_sha = "ab" + ("cd" * 31)
            orphan = store.blob_path(orphan_sha)
            orphan.parent.mkdir(parents=True, exist_ok=True)
            orphan.write_bytes(b"orphan-bytes")
            inv = store.inventory()
            self.assertFalse(inv["ok"])
            self.assertEqual(inv["unreferenced_count"], 1)
            self.assertIn(orphan_sha, inv["unreferenced"])
            self.assertEqual(inv["missing_count"], 0)
            self.assertIn(put["sha256"], [
                e["sha256"] for e in store.list_blobs()["listing"]])

    def test_detects_missing_blob(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(io.BytesIO(b"will-delete"), meta={"t": 1})
            store.blob_path(put["sha256"]).unlink()
            inv = store.inventory()
            self.assertFalse(inv["ok"])
            self.assertEqual(inv["missing_count"], 1)
            self.assertIn(put["sha256"], inv["missing"])
            self.assertEqual(inv["disk_blob_count"], 0)

    def test_cli_archive_inventory(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "archive"
            store = ArchiveStore(root)
            store.put_stream(io.BytesIO(b"cli-inv"), meta={"t": 1})
            proc = subprocess.run(
                [sys.executable, "-m", "meridian", "archive", "inventory",
                 "--root", str(root)],
                cwd=str(ROOT), check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(ROOT)})
            out = json.loads(proc.stdout)
            self.assertTrue(out["ok"])
            self.assertEqual(out["ledger_blob_count"], 1)

    @unittest.skipUnless(_go_bin() is not None, "meridian-acquire not built")
    def test_go_inventory_matches_python(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_go_bin())
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            store.put_stream(io.BytesIO(b"inv-go-parity"), meta={"t": 1})
            orphan_sha = "ef" + ("12" * 31)
            orphan = store.blob_path(orphan_sha)
            orphan.parent.mkdir(parents=True, exist_ok=True)
            orphan.write_bytes(b"orphan")
            py = store.inventory()
            go = go_worker.inventory_blobs(archive_root=str(store.root))
            self.assertEqual(py["ok"], go["ok"])
            self.assertEqual(py["missing_count"], go["missing_count"])
            self.assertEqual(py["unreferenced_count"], go["unreferenced_count"])
            self.assertEqual(set(py["unreferenced"]), set(go["unreferenced"]))


if __name__ == "__main__":
    unittest.main()
