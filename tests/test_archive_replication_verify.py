#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.replication_plan import plan_replication  # noqa: E402
from meridian.archive.replication_verify import verify_local_presence  # noqa: E402
from meridian.archive.store import ArchiveStore  # noqa: E402


class ReplicationVerifyTest(unittest.TestCase):
    def test_present_and_missing(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(td)
            data = b"hello-replication"
            dig = hashlib.sha256(data).hexdigest()
            src = Path(td) / "src.bin"
            src.write_bytes(data)
            store.put_file(src)
            other = "b" * 64
            plan = plan_replication(
                required_digests=[dig, other],
                site_inventories={"primary": [dig, other], "edge": []},
                primary_site="primary",
            )
            rep = verify_local_presence(plan, archive_root=td, site_id="edge")
            self.assertEqual(rep["present_count"], 1)
            self.assertEqual(rep["missing_count"], 1)
            self.assertEqual(rep["present"][0]["digest"], dig)


if __name__ == "__main__":
    unittest.main()
