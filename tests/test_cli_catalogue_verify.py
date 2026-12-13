#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.store import ArchiveStore  # noqa: E402
from meridian.routing import catalogue as C  # noqa: E402


class CliCatalogueVerifyTest(unittest.TestCase):
    def test_cli_catalogue_verify_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "store"
            cat = Path(td) / "cat.json"
            store = ArchiveStore(root)
            put = store.put_stream(__import__("io").BytesIO(b"graph-bytes"))
            gsha = put["sha256"]
            asha = "2" * 64
            C.register_mralt(cat, sha256=asha, graph_sha256=gsha)
            # Missing sidecar blob → exit 1
            bad = subprocess.run(
                [sys.executable, "-m", "meridian.cli", "archive",
                 "catalogue-verify", str(cat), "--root", str(root)],
                cwd=str(ROOT), capture_output=True, text=True,
            )
            self.assertEqual(bad.returncode, 1)
            # Plant sidecar then ok
            path = store.blob_path(asha)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"alt")
            good = subprocess.run(
                [sys.executable, "-m", "meridian.cli", "archive",
                 "catalogue-verify", str(cat), "--root", str(root)],
                cwd=str(ROOT), capture_output=True, text=True,
            )
            # graph present + sidecar planted, but sidecar bytes don't match
            # digest — has() only checks presence. So ok if both paths exist.
            self.assertEqual(good.returncode, 0)
            rep = json.loads(good.stdout)
            self.assertTrue(rep["ok"])

    def test_cli_catalogue_orphans(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "store"
            cat = Path(td) / "cat.json"
            store = ArchiveStore(root)
            kept = store.put_stream(__import__("io").BytesIO(b"kept"))
            orphan = store.put_stream(__import__("io").BytesIO(b"orphan"))
            C.register(cat, {"sha256": kept["sha256"], "key": "k"})
            out = subprocess.check_output(
                [sys.executable, "-m", "meridian", "archive",
                 "catalogue-verify", str(cat), "--root", str(root),
                 "--orphans"],
                cwd=str(ROOT), text=True,
            )
            doc = json.loads(out)
            self.assertEqual(doc["orphan_count"], 1)
            self.assertEqual(doc["orphans"], [orphan["sha256"]])


if __name__ == "__main__":
    unittest.main()
