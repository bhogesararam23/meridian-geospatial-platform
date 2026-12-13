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

    def test_probe_health(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        h = go_worker.probe_health()
        self.assertIsNotNone(h)
        self.assertTrue(h.get("ok"))
        self.assertEqual(h.get("service"), "meridian-acquire")
        self.assertIn("version", h)
        self.assertIn("publish", h.get("ops") or [])
        self.assertIn("check_url", h.get("ops") or [])
        self.assertIn("hash_file", h.get("ops") or [])
        self.assertIn("head_url", h.get("ops") or [])
        self.assertIn("verify_blob", h.get("ops") or [])
        self.assertIn("list_blobs", h.get("ops") or [])
        self.assertIn("stat_blob", h.get("ops") or [])
        self.assertIn("inventory_blobs", h.get("ops") or [])
        self.assertIn("verify_blobs", h.get("ops") or [])

    def test_verify_blob_after_publish(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        payload = b"go-worker-verify-blob"
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "a.bin"
            src.write_bytes(payload)
            archive = td / "archive"
            pub = go_worker.publish_local_file(
                dataset_id="t", source_path=str(src),
                archive_root=str(archive))
            ok = go_worker.verify_blob(
                archive_root=str(archive), expected_sha=pub["sha256"])
            self.assertTrue(ok.get("ok"))
            self.assertEqual(ok.get("sha256"), pub["sha256"])
            with self.assertRaises(RuntimeError):
                go_worker.verify_blob(
                    archive_root=str(archive),
                    expected_sha="a" * 64)

    def test_list_blobs_after_publish(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        payload = b"go-worker-list-blobs"
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "a.bin"
            src.write_bytes(payload)
            archive = td / "archive"
            pub = go_worker.publish_local_file(
                dataset_id="t", source_path=str(src),
                archive_root=str(archive))
            listing = go_worker.list_blobs(archive_root=str(archive))
            self.assertTrue(listing.get("ok"))
            self.assertEqual(listing.get("blob_count"), 1)
            self.assertEqual(listing.get("size_bytes"), len(payload))
            self.assertEqual(listing["listing"][0]["sha256"], pub["sha256"])

    def test_stat_blob_after_publish(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        payload = b"go-worker-stat-blob"
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "a.bin"
            src.write_bytes(payload)
            archive = td / "archive"
            pub = go_worker.publish_local_file(
                dataset_id="t", source_path=str(src),
                archive_root=str(archive))
            st = go_worker.stat_blob(
                archive_root=str(archive), expected_sha=pub["sha256"])
            self.assertTrue(st.get("ok"))
            self.assertEqual(st.get("size_bytes"), len(payload))
            self.assertEqual(st.get("sha256"), pub["sha256"])

    def test_check_url_refuses_loopback(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        with self.assertRaises(RuntimeError) as cm:
            go_worker.check_url(url="https://127.0.0.1/x")
        self.assertIn("url safety", str(cm.exception).lower())

    def test_head_url_refuses_loopback(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        with self.assertRaises(RuntimeError) as cm:
            go_worker.head_url(url="https://127.0.0.1/x")
        self.assertIn("url safety", str(cm.exception).lower())

    def test_hash_file(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"go-worker-hash-file")
            path = f.name
        try:
            r = go_worker.hash_file(source_path=path, dataset_id="t")
            self.assertTrue(r.get("ok"))
            self.assertEqual(len(r.get("sha256") or ""), 64)
            self.assertEqual(r.get("size_bytes"), 19)
        finally:
            os.unlink(path)

    def test_use_go_requires_explicit_flag(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        os.environ.pop("MERIDIAN_ACQUIRE_USE_GO", None)
        self.assertFalse(go_worker.use_go_acquire())
        os.environ["MERIDIAN_ACQUIRE_USE_GO"] = "1"
        self.assertTrue(go_worker.use_go_acquire())

    def test_file_url_to_path_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.bin"
            p.write_bytes(b"x")
            url = "file:///" + p.resolve().as_posix()
            got = Path(go_worker.file_url_to_path(url))
            self.assertTrue(got.is_file())
            self.assertEqual(got.read_bytes(), b"x")

    def test_publish_https_forwards_partial_path(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        captured = {}

        def _capture(ticket):
            captured["ticket"] = ticket
            return {"ok": True, "sha256": "a" * 64, "size_bytes": 1,
                    "path": "/tmp/x"}

        from unittest import mock
        with mock.patch.object(go_worker, "_run_ticket", side_effect=_capture):
            go_worker.publish_https(
                dataset_id="t", url="https://example.invalid/x.bin",
                archive_root="/tmp/arch", partial_path="/tmp/part.bin",
                max_bytes=10)
        self.assertEqual(captured["ticket"]["partial_path"], "/tmp/part.bin")
        self.assertEqual(captured["ticket"]["max_bytes"], 10)


if __name__ == "__main__":
    unittest.main()
