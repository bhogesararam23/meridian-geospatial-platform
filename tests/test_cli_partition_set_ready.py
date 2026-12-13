#!/usr/bin/env python3
"""CLI smoke for archive partition-set-ready (no PostGIS)."""
from __future__ import annotations

import io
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


class PartitionSetReadyCliTest(unittest.TestCase):
    def test_cli_ready_when_members_present(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            store = ArchiveStore(td / "archive")
            overlay = store.put_stream(io.BytesIO(b"overlay-bytes"))["sha256"]
            p0 = store.put_stream(io.BytesIO(b"part-0"))["sha256"]
            p1 = store.put_stream(io.BytesIO(b"part-1"))["sha256"]
            set_sha = "d" * 64
            cat = td / "cat.json"
            C.register_partition_set(
                cat,
                partition_set_sha256=set_sha,
                overlay_sha256=overlay,
                partition_shas=[p0, p1],
            )
            proc = subprocess.run(
                [
                    sys.executable, "-m", "meridian.cli", "archive",
                    "partition-set-ready",
                    "--catalogue", str(cat),
                    "--root", str(store.root),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertTrue(out["ready"])
            self.assertEqual(out["digests"]["member_count"], 2)


if __name__ == "__main__":
    unittest.main()
