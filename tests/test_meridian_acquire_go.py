#!/usr/bin/env python3
"""Parity: Go meridian-acquire local-file ticket vs Python ArchiveStore path/hash."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _binary() -> Path | None:
    env = os.environ.get("MERIDIAN_ACQUIRE_BIN")
    if env and Path(env).is_file():
        return Path(env)
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            return p
    return None


@unittest.skipUnless(_binary() is not None, "meridian-acquire binary not built")
class MeridianAcquireGoTest(unittest.TestCase):
    def test_local_file_matches_archive_layout(self):
        from meridian.archive.store import ArchiveStore
        from meridian.storage import sha256_hex

        payload = b"meridian-acquire-go-fixture-" + os.urandom(32)
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "src.bin"
            src.write_bytes(payload)
            archive = td / "archive"
            ticket = {
                "ticket_version": 1,
                "dataset_id": "test-ds",
                "source_path": str(src),
                "archive_root": str(archive),
                "fetcher": "test",
            }
            out = subprocess.check_output(
                [str(_binary())],
                input=json.dumps(ticket).encode(),
            )
            res = json.loads(out)
            self.assertTrue(res["ok"], res)
            expect = sha256_hex(payload)
            self.assertEqual(res["sha256"], expect)
            self.assertEqual(res["size_bytes"], len(payload))
            # Same layout as ArchiveStore.blob_path
            store = ArchiveStore(archive)
            self.assertEqual(Path(res["path"]), store.blob_path(expect))
            self.assertEqual(store.blob_path(expect).read_bytes(), payload)
            # Idempotent republish
            out2 = subprocess.check_output(
                [str(_binary())],
                input=json.dumps(ticket).encode(),
            )
            self.assertTrue(json.loads(out2)["ok"])


if __name__ == "__main__":
    unittest.main()
