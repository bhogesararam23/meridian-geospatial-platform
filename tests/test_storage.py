#!/usr/bin/env python3
"""GEO-0006 B: artifact storage abstraction — local backend unit tests,
S3-compatible backend tests gated on a reachable MinIO (or MERIDIAN_S3_*).
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.storage import (  # noqa: E402
    IntegrityError, LocalStore, NotFoundError, S3Store, StoreError,
    content_key, open_store, read_ref, sha256_hex)


def _payload(n: int = 1024) -> bytes:
    return (b"meridian-test-payload-" * (n // 24 + 1))[:n]


class LocalStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LocalStore(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_put_get_roundtrip(self):
        data = _payload()
        ref = self.store.put(content_key("art", data, "bin"), data)
        self.assertTrue(ref.locator.startswith("file://"))
        self.assertEqual(ref.sha256, sha256_hex(data))
        self.assertEqual(self.store.get(ref), data)
        self.assertEqual(read_ref(ref.locator), data)

    def test_get_key_roundtrip(self):
        data = _payload(256)
        key = content_key("art", data, "bin")
        self.store.put(key, data)
        self.assertEqual(self.store.get_key(key), data)
        with self.assertRaises(NotFoundError):
            self.store.get_key("art/" + ("0" * 64) + ".bin")

    def test_idempotent_reput(self):
        data = _payload(64)
        key = content_key("art", data)
        r1 = self.store.put(key, data)
        r2 = self.store.put(key, data)
        self.assertEqual(r1.locator, r2.locator)

    def test_concurrent_same_content_safe(self):
        import threading
        data = _payload(4096)
        key = content_key("art", data)
        errs = []
        def w():
            try:
                for _ in range(10):
                    self.store.put(key, data)
            except Exception as exc:  # noqa: BLE001
                errs.append(exc)
        ts = [threading.Thread(target=w) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(errs, [])

    def test_range_read(self):
        data = _payload(2048)
        ref = self.store.put(content_key("art", data), data)
        self.assertEqual(self.store.get_range(ref, 10, 19), data[10:20])
        self.assertEqual(self.store.get_range(ref.locator, 0, 4),
                         data[:5])

    def test_missing_object(self):
        with self.assertRaises(NotFoundError):
            self.store.get("file:///nonexistent/obj")
        self.assertFalse(self.store.exists("file:///nonexistent/obj"))

    def test_corrupt_existing_object_detected(self):
        data = _payload(128)
        key = content_key("art", data)
        ref = self.store.put(key, data)
        p = Path(ref.locator[7:]) if os.name == "posix" else None
        # resolve via _local_path for Windows file:// URIs
        from meridian.storage import _local_path
        _local_path(ref.locator).write_bytes(b"corrupted!!")
        with self.assertRaises(IntegrityError):
            self.store.put(key, data)

    def test_non_content_addressed_key_rejected(self):
        with self.assertRaises(StoreError):
            self.store.put("art/not-a-digest", _payload(32))

    def test_path_traversal_key_rejected(self):
        data = _payload(32)
        with self.assertRaises(StoreError):
            self.store.put("../" + content_key("x", data), data)

    def test_head_and_delete(self):
        data = _payload(256)
        ref = self.store.put(content_key("art", data), data)
        h = self.store.head(ref)
        self.assertEqual(h["size"], len(data))
        self.assertEqual(h["sha256"], sha256_hex(data))
        self.store.delete(ref)
        self.assertFalse(self.store.exists(ref))

    def test_open_store_local_spec(self):
        s = open_store(f"local://{self.tmp.name}")
        data = _payload(48)
        ref = s.put(content_key("k", data), data)
        self.assertEqual(s.get(ref), data)


class LegacyLocatorTest(unittest.TestCase):
    """M3 artifacts used absolute paths — they must remain readable."""

    def test_absolute_path_readable(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "old-release.geojson"
            p.write_bytes(b'{"type":"FeatureCollection"}')
            self.assertEqual(read_ref(str(p)),
                             b'{"type":"FeatureCollection"}')
            self.assertTrue(LocalStore("/").exists(str(p))
                            if os.name == "posix" else True)


# ---------------- S3 / MinIO ----------------

def _s3_store():
    """Return a configured S3Store or None when no backend is reachable."""
    endpoint = os.environ.get("MERIDIAN_S3_ENDPOINT")
    bucket = os.environ.get("MERIDIAN_S3_BUCKET", "meridian-test")
    ak = os.environ.get("AWS_ACCESS_KEY_ID") or "minioadmin"
    sk = os.environ.get("AWS_SECRET_ACCESS_KEY") or "minioadmin"
    if not endpoint:
        return None
    try:
        import boto3
        c = boto3.client("s3", endpoint_url=endpoint,
                         aws_access_key_id=ak, aws_secret_access_key=sk)
        try:
            c.head_bucket(Bucket=bucket)
        except Exception:
            c.create_bucket(Bucket=bucket)
        return S3Store(bucket, prefix="test", endpoint_url=endpoint,
                       access_key=ak, secret_key=sk)
    except Exception:
        return None


@unittest.skipUnless(_s3_store() is not None,
                     "no S3/MinIO endpoint (set MERIDIAN_S3_ENDPOINT)")
class S3StoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = _s3_store()

    def test_put_get_roundtrip(self):
        data = _payload(1024)
        ref = self.store.put(content_key("s3art", data, "bin"), data,
                             content_type="application/octet-stream")
        self.assertTrue(ref.locator.startswith("s3://"))
        self.assertEqual(self.store.get(ref), data)

    def test_range_read(self):
        data = _payload(4096)
        ref = self.store.put(content_key("s3art", data), data)
        self.assertEqual(self.store.get_range(ref, 100, 199),
                         data[100:200])

    def test_idempotent_reput_and_exists(self):
        data = _payload(512)
        key = content_key("s3art", data)
        r1 = self.store.put(key, data)
        r2 = self.store.put(key, data)
        self.assertEqual(r1.locator, r2.locator)
        self.assertTrue(self.store.exists(r1))
        h = self.store.head(r1)
        self.assertEqual(h["size"], len(data))

    def test_missing_object(self):
        with self.assertRaises(NotFoundError):
            self.store.get("s3://" + self.store.bucket + "/nope/missing")

    def test_checksum_via_read_ref(self):
        data = _payload(2048)
        ref = self.store.put(content_key("s3art", data), data)
        prev = {k: os.environ.get(k) for k in
                ("MERIDIAN_S3_ACCESS_KEY", "MERIDIAN_S3_SECRET_KEY")}
        os.environ["MERIDIAN_S3_ACCESS_KEY"] = (
            os.environ.get("AWS_ACCESS_KEY_ID") or "minioadmin")
        os.environ["MERIDIAN_S3_SECRET_KEY"] = (
            os.environ.get("AWS_SECRET_ACCESS_KEY") or "minioadmin")
        try:
            self.assertEqual(sha256_hex(read_ref(ref.locator)), ref.sha256)
        finally:
            for k, v in prev.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_put_file_above_multipart_threshold(self):
        size = 9 * 1024 * 1024
        blob = (b"meridian-s3-part\n" * (size // 17 + 1))[:size]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blob.bin"
            path.write_bytes(blob)
            ref = self.store.put_file("s3art", path, ext="bin")
        self.assertEqual(ref.size_bytes, size)
        self.assertEqual(self.store.head(ref)["size"], size)
        self.assertEqual(self.store.get_range(ref, 0, 16), blob[:17])
        self.assertEqual(self.store.get_range(ref, size - 17, size - 1),
                         blob[-17:])


class _Chunks:
    def __init__(self, data: bytes):
        self.data = data
        self.i = 0

    def read(self, n=-1):
        if self.i >= len(self.data):
            return b""
        if n is None or n < 0:
            n = len(self.data) - self.i
        part = self.data[self.i:self.i + n]
        self.i += len(part)
        return part

    def close(self):
        return None


class S3ChecksumContractTest(unittest.TestCase):
    """No network. A same-size object is not treated as the right bytes."""

    def _store(self, client):
        store = S3Store.__new__(S3Store)
        store.bucket = "bucket"
        store.prefix = ""
        store._s3 = client
        return store

    def test_same_size_corrupt_object_is_rejected(self):
        good = b"a" * 64
        bad = b"b" * 64
        key = content_key("art", good)

        class Client:
            puts = 0

            def head_object(self, **kwargs):
                return {"ContentLength": len(bad)}

            def get_object(self, **kwargs):
                return {"Body": _Chunks(bad)}

            def put_object(self, **kwargs):
                self.puts += 1

        client = Client()
        with self.assertRaises(IntegrityError):
            self._store(client).put(key, good)
        self.assertEqual(client.puts, 0)

    def test_matching_object_is_reused_without_upload(self):
        good = b"c" * 32
        key = content_key("art", good)

        class Client:
            puts = 0

            def head_object(self, **kwargs):
                return {"ContentLength": len(good)}

            def get_object(self, **kwargs):
                return {"Body": _Chunks(good)}

            def put_object(self, **kwargs):
                self.puts += 1

        client = Client()
        ref = self._store(client).put(key, good)
        self.assertEqual(client.puts, 0)
        self.assertEqual(ref.sha256, sha256_hex(good))

    def test_missing_object_is_uploaded_then_hashed(self):
        try:
            from botocore.exceptions import ClientError
        except ImportError:
            self.skipTest("botocore is not installed")
        good = b"d" * 40
        key = content_key("art", good)

        class Client:
            def __init__(self):
                self.body = None

            def head_object(self, **kwargs):
                if self.body is None:
                    raise ClientError(
                        {"Error": {"Code": "NoSuchKey"},
                         "ResponseMetadata": {"HTTPStatusCode": 404}},
                        "HeadObject")
                return {"ContentLength": len(self.body)}

            def get_object(self, **kwargs):
                return {"Body": _Chunks(self.body)}

            def put_object(self, **kwargs):
                self.body = kwargs["Body"]

            def delete_object(self, **kwargs):
                self.body = None

        client = Client()
        ref = self._store(client).put(key, good)
        self.assertEqual(ref.size_bytes, len(good))
        self.assertEqual(client.body, good)


if __name__ == "__main__":
    unittest.main()
