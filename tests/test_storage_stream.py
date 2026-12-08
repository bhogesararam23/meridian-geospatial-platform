"""GEO-0011 M9-E §8.4: bounded-memory artifact publication."""
import os
import tempfile
import tracemalloc
import unittest
from pathlib import Path

from meridian.storage import (IntegrityError, LocalStore, content_key,
                              sha256_file, sha256_hex)


class PutFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = LocalStore(Path(self.tmp.name) / "store")
        self.src = Path(self.tmp.name) / "src.bin"

    def _write(self, data: bytes):
        self.src.write_bytes(data)

    def test_same_ref_as_in_memory_put(self):
        data = os.urandom(300_000)
        self._write(data)
        a = self.store.put_file("tilesets", self.src, ext="pmtiles")
        b = self.store.put(content_key("tilesets", data, "pmtiles"), data)
        self.assertEqual(a.locator, b.locator)
        self.assertEqual(a.sha256, sha256_hex(data))
        self.assertEqual(a.size_bytes, len(data))
        self.assertEqual(self.store.get(a), data)

    def test_idempotent_republish(self):
        self._write(b"x" * 1000)
        a = self.store.put_file("k", self.src, ext="bin")
        b = self.store.put_file("k", self.src, ext="bin")
        self.assertEqual(a, b)
        objs = [p for p in (Path(self.tmp.name) / "store").rglob("*")
                if p.is_file()]
        self.assertEqual(len(objs), 1)

    def test_corrupt_existing_object_detected(self):
        self._write(b"payload" * 100)
        ref = self.store.put_file("k", self.src, ext="bin")
        from meridian.storage import _local_path
        _local_path(ref.locator).write_bytes(b"tampered")
        with self.assertRaises(IntegrityError):
            self.store.put_file("k", self.src, ext="bin")

    def test_no_temp_files_left_behind(self):
        self._write(b"y" * 5000)
        self.store.put_file("k", self.src, ext="bin")
        left = [p.name for p in (Path(self.tmp.name) / "store").rglob(
            ".tmp-*")]
        self.assertEqual(left, [])

    def test_head_streams_hash(self):
        self._write(b"z" * 4096)
        ref = self.store.put_file("k", self.src, ext="bin")
        self.assertEqual(self.store.head(ref)["sha256"], ref.sha256)

    def test_peak_memory_is_bounded_not_proportional_to_size(self):
        size = 48 * 1024 * 1024
        with open(self.src, "wb") as fh:
            blk = os.urandom(1024 * 1024)
            for _ in range(48):
                fh.write(blk)
        tracemalloc.start()
        try:
            ref = self.store.put_file("big", self.src, ext="pmtiles")
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(ref.size_bytes, size)
        self.assertEqual(ref.sha256, sha256_file(self.src)[0])
        # whole-file buffering would peak >= 48 MiB; streaming stays at
        # a few chunks
        self.assertLess(peak, 6 * 1024 * 1024, f"peak {peak} bytes")


if __name__ == "__main__":
    unittest.main()
