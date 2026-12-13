#!/usr/bin/env python3
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing import mralt_publish as P  # noqa: E402
from meridian.storage import LocalStore  # noqa: E402


def _tiny_mralt(path: Path, *, k: int = 1, n: int = 3) -> None:
    with open(path, "wb") as f:
        f.write(b"MRALT01\0")
        f.write(struct.pack("<II", k, n))
        for i in range(k):
            f.write(struct.pack("<I", i))
        for _ in range(k):
            for j in range(n):
                f.write(struct.pack("<d", float(j)))


class MraltPublishTest(unittest.TestCase):
    def test_publish_register_verify(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = LocalStore(root / "obj")
            mralt = root / "t.mralt"
            _tiny_mralt(mralt)
            gsha = "a" * 64
            rec = P.publish_file(mralt, graph_sha256=gsha, store=store,
                                 landmarks=1)
            self.assertEqual(rec["format"], "MRALT01")
            self.assertTrue(rec["key"].startswith("routing/alt/"))
            cat = root / "cat.json"
            entry = P.register_catalogue(rec, cat)
            self.assertEqual(entry["kind"], "mralt")
            v = P.verify_record(rec, store=store)
            self.assertTrue(v["ok"])

    def test_rejects_bad_magic(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.mralt"
            p.write_bytes(b"NOTALT01")
            with self.assertRaises(ValueError):
                P.publish_file(p, graph_sha256="b" * 64,
                               store=LocalStore(Path(td) / "obj"))


if __name__ == "__main__":
    unittest.main()
