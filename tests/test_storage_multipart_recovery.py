#!/usr/bin/env python3
"""S3Store incomplete multipart inventory / stale abort (mocked)."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from meridian.storage import S3Store


class MultipartRecoveryTest(unittest.TestCase):
    def _store(self) -> S3Store:
        # Bypass boto3 client construction.
        store = object.__new__(S3Store)
        store.bucket = "meridian-test"
        store.prefix = "artifacts"
        store._s3 = MagicMock()
        return store

    def test_inventory_incomplete_uploads(self):
        store = self._store()
        store._s3.list_multipart_uploads.return_value = {
            "Uploads": [
                {
                    "Key": "artifacts/routing/a" + "0" * 63,
                    "UploadId": "u1",
                    "Initiated": datetime(2026, 1, 1, tzinfo=timezone.utc),
                    "StorageClass": "STANDARD",
                },
            ],
            "IsTruncated": False,
        }
        inv = store.inventory_incomplete_uploads()
        self.assertEqual(inv["incomplete_count"], 1)
        self.assertEqual(inv["uploads"][0]["upload_id"], "u1")
        store._s3.list_multipart_uploads.assert_called()

    def test_abort_stale_dry_run_and_execute(self):
        store = self._store()
        old = datetime(2026, 1, 1, tzinfo=timezone.utc)
        young = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
        store._s3.list_multipart_uploads.return_value = {
            "Uploads": [
                {"Key": "artifacts/old", "UploadId": "old",
                 "Initiated": old},
                {"Key": "artifacts/young", "UploadId": "young",
                 "Initiated": young},
            ],
            "IsTruncated": False,
        }
        now = young + timedelta(minutes=5)
        dry = store.abort_stale_incomplete_uploads(
            max_age_s=3600, dry_run=True, now=now)
        self.assertEqual(dry["stale_count"], 1)
        self.assertEqual(dry["kept_count"], 1)
        store._s3.abort_multipart_upload.assert_not_called()

        store._s3.list_multipart_uploads.return_value = {
            "Uploads": [
                {"Key": "artifacts/old", "UploadId": "old",
                 "Initiated": old},
            ],
            "IsTruncated": False,
        }
        exe = store.abort_stale_incomplete_uploads(
            max_age_s=3600, dry_run=False, now=now)
        self.assertEqual(exe["stale_count"], 1)
        self.assertTrue(exe["stale"][0].get("aborted"))
        store._s3.abort_multipart_upload.assert_called_once()


if __name__ == "__main__":
    unittest.main()
