#!/usr/bin/env python3
"""Opt-in engine path: MERIDIAN_ACQUIRE_USE_GO + file:// → Go worker + ledger."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.acquire.engine import acquire  # noqa: E402
from meridian.archive.store import ArchiveStore, IntegrityError  # noqa: E402
from meridian.storage import sha256_hex  # noqa: E402


def _bin() -> Path | None:
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            return p
    return None


def _make_card(dataset_id: str, url: str) -> dict:
    return {
        "schema_version": "1.0",
        "dataset_id": dataset_id,
        "provider_id": "test-prov",
        "title": "T",
        "category": "other",
        "coverage": {"type": "global"},
        "access": {
            "landing_page": "https://example.com/ds",
            "download_urls": [{"url": url, "format": "bin", "access": "direct"}],
            "formats": ["bin"],
            "access_mechanism": "direct_download",
            "auth_required": "none",
            "availability": "available",
        },
        "licence": {
            "name": "CC0", "spdx_id": "CC0-1.0",
            "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "scope": "dataset",
            "permissions": {"redistribution": "yes", "modification": "yes",
                            "commercial_use": "yes", "share_alike": "no"},
            "database_rights": "none_identified",
            "restrictions": [],
            "verification": {"status": "verified", "method": "t",
                             "evaluated_at": "2026-12-02"},
        },
        "licence_domain": "open",
        "evaluation_status": "verified",
        "admission_status": "accepted",
        "evidence": [{"url": "https://example.com/lic", "supports": ["licence"],
                      "checked_at": "2026-12-02", "result": "ok"}],
    }


class AcknowledgeExternalBlobTest(unittest.TestCase):
    def test_ack_verifies_and_ledgers(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            store = ArchiveStore(td / "archive")
            payload = b"ack-external-" + os.urandom(8)
            sha = sha256_hex(payload)
            dest = store.blob_path(sha)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
            rec = store.acknowledge_external_blob(
                sha, size_bytes=len(payload), source="file:///x",
                meta={"via": "test"})
            self.assertEqual(rec["sha256"], sha)
            ops = [e["op"] for e in store.ledger_entries()]
            self.assertIn("acquire", ops)
            self.assertTrue(store.verify()["ok"])

    def test_ack_rejects_bad_hash(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            dest = store.blob_path("a" * 64)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"not-matching")
            with self.assertRaises(IntegrityError):
                store.acknowledge_external_blob("a" * 64)


@unittest.skipUnless(_bin() is not None, "meridian-acquire binary not built")
class GoEngineOptInTest(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.copy()
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        os.environ["MERIDIAN_ACQUIRE_USE_GO"] = "1"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    def test_file_url_uses_go_and_writes_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            payload = b"go-engine-optin-" + os.urandom(16)
            src = td / "payload.bin"
            src.write_bytes(payload)
            datasets = td / "ds"
            datasets.mkdir()
            url = "file:///" + src.resolve().as_posix()
            card = _make_card("go-file-ds", url)
            (datasets / "go-file-ds.json").write_text(json.dumps(card))
            store = ArchiveStore(td / "archive")
            result = acquire("go-file-ds", store, datasets_dir=datasets,
                             allow_file=True)
            self.assertEqual(result["sha256"], sha256_hex(payload))
            self.assertEqual(result["manifest"]["fetcher"], "go_worker")
            self.assertTrue(store.verify()["ok"])
            self.assertEqual(store.blob_path(result["sha256"]).read_bytes(),
                             payload)

    def test_default_off_even_with_bin(self):
        os.environ.pop("MERIDIAN_ACQUIRE_USE_GO", None)
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            payload = b"python-default-" + os.urandom(8)
            src = td / "p.bin"
            src.write_bytes(payload)
            datasets = td / "ds"
            datasets.mkdir()
            url = "file:///" + src.resolve().as_posix()
            card = _make_card("py-file-ds", url)
            (datasets / "py-file-ds.json").write_text(json.dumps(card))
            store = ArchiveStore(td / "archive")
            with mock.patch("meridian.acquire.go_worker.publish_local_file") as pub:
                result = acquire("py-file-ds", store, datasets_dir=datasets,
                                 allow_file=True)
                pub.assert_not_called()
            self.assertEqual(result["manifest"]["fetcher"], "python")
            self.assertEqual(result["sha256"], sha256_hex(payload))

    def test_https_passes_partial_path_when_dir_set(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            partial_dir = td / "partials"
            os.environ["MERIDIAN_ACQUIRE_PARTIAL_DIR"] = str(partial_dir)
            datasets = td / "ds"
            datasets.mkdir()
            card = _make_card("go-https-ds", "https://example.invalid/x.bin")
            (datasets / "go-https-ds.json").write_text(json.dumps(card))
            store = ArchiveStore(td / "archive")
            with mock.patch("meridian.acquire.go_worker.publish_https") as pub:
                pub.return_value = {
                    "sha256": "b" * 64, "size_bytes": 3, "path": "/x",
                    "fetcher": "go",
                }
                with mock.patch(
                        "meridian.archive.store.ArchiveStore.acknowledge_external_blob"):
                    acquire("go-https-ds", store, datasets_dir=datasets)
                kwargs = pub.call_args.kwargs
                self.assertEqual(
                    kwargs.get("partial_path"),
                    str(partial_dir / "go-https-ds.partial"))
                self.assertTrue(partial_dir.is_dir())


if __name__ == "__main__":
    unittest.main()
