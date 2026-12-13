#!/usr/bin/env python3
"""Python bridge to Go meridian-acquire (local file)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.acquire import go_worker  # noqa: E402
from meridian.archive.store import ArchiveStore  # noqa: E402
from meridian.storage import sha256_hex  # noqa: E402


def _bin() -> Path | None:
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            return p
    return None


@unittest.skipUnless(_bin() is not None, "meridian-acquire binary not built")
class GoWorkerBridgeTest(unittest.TestCase):
    def test_publish_via_python_bridge(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        payload = b"go-worker-bridge-" + os.urandom(16)
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "a.bin"
            src.write_bytes(payload)
            archive = td / "archive"
            res = go_worker.publish_local_file(
                dataset_id="t", source_path=str(src),
                archive_root=str(archive))
            expect = sha256_hex(payload)
            self.assertEqual(res["sha256"], expect)
            store = ArchiveStore(archive)
            self.assertEqual(store.blob_path(expect).read_bytes(), payload)


if __name__ == "__main__":
    unittest.main()
