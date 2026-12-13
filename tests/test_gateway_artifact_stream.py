#!/usr/bin/env python3
"""Artifact downloads stream; no per-GET re-hash (#11)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class ArtifactStreamTest(unittest.TestCase):
    def test_local_file_response_does_not_read_or_hash(self):
        from fastapi.responses import FileResponse
        from meridian.gateway import catalogue

        tmp = tempfile.NamedTemporaryFile(delete=False)
        try:
            tmp.write(b"hello-artifact")
            tmp.close()
            size = os.path.getsize(tmp.name)
            conn = MagicMock()
            conn.execute.return_value.fetchone.return_value = (
                "geojson", tmp.name, "abc" * 21 + "ab", size, "active",
            )
            with patch.object(catalogue, "open_store_from_locator") as p_s3, \
                 patch("hashlib.sha256") as p_hash:
                resp = catalogue.download_artifact(conn, "art-1", {})
            self.assertIsInstance(resp, FileResponse)
            p_s3.assert_not_called()
            p_hash.assert_not_called()
            self.assertEqual(resp.headers["X-Checksum-Sha256"],
                             "abc" * 21 + "ab")
        finally:
            os.unlink(tmp.name)

    def test_sparse_100mb_constructs_without_full_read(self):
        from fastapi.responses import FileResponse
        from meridian.gateway import catalogue

        fd, path = tempfile.mkstemp()
        os.close(fd)
        try:
            with open(path, "wb") as fh:
                fh.truncate(100 * 1024 * 1024)
            conn = MagicMock()
            conn.execute.return_value.fetchone.return_value = (
                "pmtiles", path, "d" * 64, 100 * 1024 * 1024, "active",
            )
            rss_before = _rss_kb()
            with patch("meridian.storage.read_ref",
                       side_effect=AssertionError("read_ref must not run")):
                resp = catalogue.download_artifact(conn, "big", {})
            rss_after = _rss_kb()
            self.assertIsInstance(resp, FileResponse)
            if rss_before is not None and rss_after is not None:
                # FileResponse must not load 100 MiB into RSS.
                self.assertLess(rss_after - rss_before, 20 * 1024)
        finally:
            os.unlink(path)

    def test_s3_range_is_206_chunked(self):
        from fastapi.responses import StreamingResponse
        from meridian.gateway import catalogue

        store = MagicMock()
        store.get_range.return_value = b"xy"
        store.head.return_value = {"size": 10}
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = (
            "geojson", "s3://b/k", "e" * 64, 10, "active",
        )
        with patch.object(catalogue, "open_store_from_locator",
                          return_value=store):
            resp = catalogue.download_artifact(
                conn, "a", {"range": "bytes=2-3"})
        self.assertIsInstance(resp, StreamingResponse)
        self.assertEqual(resp.status_code, 206)
        self.assertEqual(resp.headers["Content-Range"], "bytes 2-3/10")
        store.get_range.assert_not_called()  # lazy until iterated
        chunks = []
        for part in catalogue._iter_store_range(store, "s3://b/k", 2, 3):
            chunks.append(part)
        self.assertEqual(b"".join(chunks), b"xy")
        store.get_range.assert_called_with("s3://b/k", 2, 3)


def _rss_kb():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except Exception:
        return None


if __name__ == "__main__":
    unittest.main()
