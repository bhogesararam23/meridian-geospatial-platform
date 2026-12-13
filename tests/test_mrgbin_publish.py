"""Content-addressed MRGBIN01 publish + verify (no Postgres required)."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import mrgbin_publish  # noqa: E402
from meridian.storage import LocalStore  # noqa: E402


def _tiny_mrgbin(path: Path) -> None:
    edges = [(0, 1), (2, 3)]
    node_count = 5
    recs = []
    for i, (u, v) in enumerate(edges):
        rec = struct.pack("<QIId", i + 1, u, v, 10.0)
        rec += struct.pack("<B", 0)
        rec += b"\x00\x00\x00"
        rec += b"S1400\x00\x00\x00"
        rec += struct.pack("<d", float("nan"))
        recs.append(rec)
    path.write_bytes(
        b"MRGBIN01" + struct.pack("<II", node_count, len(edges)) + b"".join(recs))


class MrgbinPublishTest(unittest.TestCase):
    def test_publish_and_verify(self):
        with tempfile.TemporaryDirectory() as td:
            store = LocalStore(td)
            src = Path(td) / "g.mrgbin"
            _tiny_mrgbin(src)
            rec = mrgbin_publish.publish_file(
                src, store=store, generation_id="gen-test",
                directionality={"all_unknown": True})
            self.assertTrue(rec["key"].startswith("routing/mrgbin/"))
            self.assertEqual(rec["mrgbin_version"], "MRGBIN01")
            self.assertEqual(rec["generation_id"], "gen-test")
            v = mrgbin_publish.verify_record(rec, store=store)
            self.assertTrue(v["ok"])
            self.assertEqual(v["magic"], "MRGBIN01")
            self.assertEqual(v["sha256"], rec["sha256"])
            cat = Path(td) / "catalogue.json"
            entry = mrgbin_publish.register_catalogue(rec, cat)
            self.assertEqual(entry["sha256"], rec["sha256"])
            self.assertTrue(cat.is_file())

    def test_rejects_non_mrgbin(self):
        with tempfile.TemporaryDirectory() as td:
            store = LocalStore(td)
            bad = Path(td) / "x.bin"
            bad.write_bytes(b"NOTMRGBIN")
            with self.assertRaises(ValueError):
                mrgbin_publish.publish_file(bad, store=store)


if __name__ == "__main__":
    unittest.main()
