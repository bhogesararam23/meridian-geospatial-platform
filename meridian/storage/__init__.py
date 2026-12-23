"""Portable artifact storage (GEO-0006 / M4, Workstream B).

Content-addressed object storage abstraction used by releases and tile
archives. Backends: local filesystem (dev/test) and S3-compatible object
storage (MinIO in dev, any S3 in deployment). Artifact references are
backend-independent URIs:

    file:///abs/path            local backend
    s3://bucket/key             S3 backend
    <absolute path>             LEGACY M3 locator — resolved as local file

Integrity: every object key embeds the sha256 of its content; put() is
idempotent (same key + same content = no-op; same key + different content
is impossible by construction). Reads verify sha256 when expected_hash is
given.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from datetime import UTC


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_CHUNK = 1 << 20  # 1 MiB streaming chunk


def sha256_file(path: str | Path) -> tuple[str, int]:
    """Streaming sha256 + size of a file — O(chunk) memory."""
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as fh:
        while True:
            b = fh.read(_CHUNK)
            if not b:
                return h.hexdigest(), n
            h.update(b)
            n += len(b)


class StoreError(Exception):
    pass


class NotFoundError(StoreError):
    pass


class IntegrityError(StoreError):
    pass


@dataclass(frozen=True)
class ObjectRef:
    backend: str          # "local" | "s3"
    locator: str          # file:///... or s3://bucket/key
    sha256: str
    size_bytes: int

    def __str__(self) -> str:
        return self.locator


class ObjectStore(Protocol):
    backend: str

    def put(self, key: str, data: bytes, content_type: str | None = None
            ) -> ObjectRef: ...
    def put_file(self, kind: str, path: str | Path, ext: str | None = None,
                 content_type: str | None = None) -> ObjectRef: ...
    def get(self, ref: str | ObjectRef) -> bytes: ...
    def get_key(self, key: str) -> bytes: ...
    def get_range(self, ref: str | ObjectRef, start: int,
                  end: int) -> bytes: ...
    def exists(self, ref: str | ObjectRef) -> bool: ...
    def head(self, ref: str | ObjectRef) -> dict: ...
    def delete(self, ref: str | ObjectRef) -> None: ...  # temp artifacts only


def content_key(kind: str, data: bytes, ext: str | None = None) -> str:
    """Deterministic content-addressed key: <kind>/<sha256>[.<ext>]."""
    digest = sha256_hex(data)
    return f"{kind}/{digest}" + (f".{ext}" if ext else "")


# ---------------- local backend ----------------

class LocalStore:
    """Filesystem backend. Atomic publish via tmp-file + os.replace."""

    backend = "local"

    def __init__(self, root: str | Path):
        import threading
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()  # serialize publishes per store

    def _path(self, key: str) -> Path:
        # keys are content-addressed hex paths — reject traversal anyway
        if ".." in key.split("/") or key.startswith("/"):
            raise StoreError(f"unsafe object key {key!r}")
        return self.root / key

    def _ref(self, key: str, digest: str, size: int) -> ObjectRef:
        p = self._path(key)
        return ObjectRef("local", p.as_uri(), digest, size)

    def put(self, key: str, data: bytes,
            content_type: str | None = None) -> ObjectRef:
        digest = sha256_hex(data)
        # content-addressed contract: key must embed this digest
        if digest[:16] not in key:
            raise StoreError(
                f"key {key!r} is not content-addressed for sha256 {digest}")
        p = self._path(key)
        with self._lock:
            if p.exists():
                existing, existing_size = sha256_file(p)
                if existing != digest:
                    raise IntegrityError(f"existing object corrupt: {key}")
                return self._ref(key, digest, existing_size)
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".tmp-")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                os.replace(tmp, p)  # atomic on same filesystem
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        return self._ref(key, digest, len(data))

    def _key_of(self, ref: str | ObjectRef) -> str:
        loc = ref.locator if isinstance(ref, ObjectRef) else ref
        if loc.startswith("file://"):
            p = Path(loc[7:])
        else:
            p = Path(loc)  # legacy absolute path
        try:
            return str(p.resolve().relative_to(self.root))
        except ValueError:
            # legacy locator outside root: still readable as a plain path
            return ""

    def put_file(self, kind: str, path: str | Path, ext: str | None = None,
                 content_type: str | None = None) -> ObjectRef:
        """Bounded-memory publish of an on-disk file: one hashing pass,
        then a chunked copy into the content-addressed key (atomic
        os.replace). Memory is O(chunk) regardless of file size."""
        import shutil
        digest, size = sha256_file(path)
        key = f"{kind}/{digest}" + (f".{ext}" if ext else "")
        p = self._path(key)
        with self._lock:
            if p.exists():
                if sha256_file(p)[0] != digest:
                    raise IntegrityError(f"existing object corrupt: {key}")
                return self._ref(key, digest, size)
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".tmp-")
            try:
                with os.fdopen(fd, "wb") as out, open(path, "rb") as src:
                    shutil.copyfileobj(src, out, _CHUNK)
                if sha256_file(tmp)[0] != digest:
                    raise IntegrityError(
                        f"source file changed during publish: {path}")
                os.replace(tmp, p)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        return self._ref(key, digest, size)

    def get(self, ref: str | ObjectRef) -> bytes:
        loc = ref.locator if isinstance(ref, ObjectRef) else ref
        p = _local_path(loc)
        if not p.is_file():
            raise NotFoundError(f"object not found: {loc}")
        return p.read_bytes()

    def get_key(self, key: str) -> bytes:
        """Fetch by content-addressed key under this store root."""
        p = self._path(key)
        if not p.is_file():
            raise NotFoundError(f"object not found: {key}")
        return p.read_bytes()

    def get_range(self, ref: str | ObjectRef, start: int,
                  end: int) -> bytes:
        loc = ref.locator if isinstance(ref, ObjectRef) else ref
        p = _local_path(loc)
        if not p.is_file():
            raise NotFoundError(f"object not found: {loc}")
        with open(p, "rb") as fh:
            fh.seek(start)
            return fh.read(end - start + 1)

    def exists(self, ref: str | ObjectRef) -> bool:
        loc = ref.locator if isinstance(ref, ObjectRef) else ref
        p = _local_path(loc)
        return p.is_file()

    def head(self, ref: str | ObjectRef) -> dict:
        loc = ref.locator if isinstance(ref, ObjectRef) else ref
        p = _local_path(loc)
        if not p.is_file():
            raise NotFoundError(f"object not found: {loc}")
        st = p.stat()
        return {"size": st.st_size, "sha256": sha256_file(p)[0],
                "etag": None, "content_type": None}

    def delete(self, ref: str | ObjectRef) -> None:
        loc = ref.locator if isinstance(ref, ObjectRef) else ref
        p = _local_path(loc)
        try:
            p.unlink()
        except FileNotFoundError:
            pass


# ---------------- S3-compatible backend ----------------

class S3Store:
    """S3-compatible backend via boto3 (MinIO in dev/test; any S3 in prod).

    Config: bucket, prefix, endpoint_url (MinIO), region, credentials —
    all via explicit args or standard AWS_* / MERIDIAN_S3_* env vars.
    """

    backend = "s3"

    def __init__(self, bucket: str, prefix: str = "",
                 endpoint_url: str | None = None,
                 region: str | None = None,
                 access_key: str | None = None,
                 secret_key: str | None = None):
        import boto3
        from botocore.config import Config
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        kwargs = {}
        # when_required: do not attach CRC32 checksums that s3mock accepts
        # on CreateMultipartUpload and then rejects on Complete. Meridian
        # checks SHA-256 itself; the S3 ETag is not that digest.
        config_kwargs = {
            "request_checksum_calculation": "when_required",
            "response_checksum_validation": "when_required",
        }
        if endpoint_url:
            kwargs["endpoint_url"] = endpoint_url
            config_kwargs["s3"] = {"addressing_style": "path"}
        kwargs["config"] = Config(**config_kwargs)
        if region:
            kwargs["region_name"] = region
        if access_key:
            kwargs["aws_access_key_id"] = access_key
            kwargs["aws_secret_access_key"] = secret_key or ""
        self._s3 = boto3.client("s3", **kwargs)

    def _key(self, key: str) -> str:
        return f"{self.prefix}/{key}" if self.prefix else key

    def _parse(self, ref: str | ObjectRef) -> str:
        loc = ref.locator if isinstance(ref, ObjectRef) else ref
        if not loc.startswith("s3://"):
            raise StoreError(f"not an s3 ref: {loc!r}")
        rest = loc[5:]
        bucket, _, key = rest.partition("/")
        if bucket != self.bucket:
            raise StoreError(f"ref bucket {bucket!r} != {self.bucket!r}")
        return key

    def put(self, key: str, data: bytes,
            content_type: str | None = None) -> ObjectRef:
        digest = sha256_hex(data)
        if digest[:16] not in key:
            raise StoreError(
                f"key {key!r} is not content-addressed for sha256 {digest}")
        full = self._key(key)
        # A matching ContentLength is not a checksum. ETag is not SHA-256.
        if self._object_matches(full, digest, len(data)):
            return ObjectRef("s3", f"s3://{self.bucket}/{full}",
                             digest, len(data))
        extra = {"ContentType": content_type} if content_type else {}
        self._s3.put_object(Bucket=self.bucket, Key=full, Body=data, **extra)
        if not self._object_matches(full, digest, len(data)):
            self._delete_quiet(full)
            raise IntegrityError(f"uploaded object checksum mismatch: {full}")
        return ObjectRef("s3", f"s3://{self.bucket}/{full}", digest,
                         len(data))

    def put_file(self, kind: str, path: str | Path, ext: str | None = None,
                 content_type: str | None = None) -> ObjectRef:
        """Bounded-memory upload: streaming hash, then boto3
        upload_file (managed multipart; never reads the file whole)."""
        digest, size = sha256_file(path)
        key = f"{kind}/{digest}" + (f".{ext}" if ext else "")
        full = self._key(key)
        if self._object_matches(full, digest, size):
            return ObjectRef("s3", f"s3://{self.bucket}/{full}",
                             digest, size)
        from boto3.s3.transfer import TransferConfig
        extra = {"ExtraArgs": {"ContentType": content_type}} \
            if content_type else {}
        # 8 MiB parts, at most four in flight. boto3 aborts the multipart
        # upload if the transfer raises.
        extra["Config"] = TransferConfig(
            multipart_threshold=8 * 1024 * 1024,
            multipart_chunksize=8 * 1024 * 1024,
            max_concurrency=4)
        try:
            self._s3.upload_file(str(path), self.bucket, full, **extra)
        except Exception:
            self._abort_incomplete(full)
            raise
        if not self._object_matches(full, digest, size):
            self._delete_quiet(full)
            raise IntegrityError(f"uploaded object checksum mismatch: {full}")
        return ObjectRef("s3", f"s3://{self.bucket}/{full}", digest, size)

    def _object_matches(self, full: str, digest: str, size: int) -> bool:
        """True when the stored object hashes to ``digest``.

        Missing objects return False. A present object with a different
        size or hash is corruption, not a cue to overwrite quietly.
        """
        try:
            head = self._s3.head_object(Bucket=self.bucket, Key=full)
        except Exception as exc:
            if self._is_not_found(exc):
                return False
            raise
        if int(head.get("ContentLength") or -1) != size:
            raise IntegrityError(
                f"existing object size disagrees with content hash: {full}")
        body = self._s3.get_object(Bucket=self.bucket, Key=full)["Body"]
        h = hashlib.sha256()
        try:
            while True:
                chunk = body.read(_CHUNK)
                if not chunk:
                    break
                h.update(chunk)
        finally:
            close = getattr(body, "close", None)
            if close:
                close()
        if h.hexdigest() != digest:
            raise IntegrityError(f"existing object corrupt: {full}")
        return True

    def _abort_incomplete(self, full: str) -> None:
        try:
            resp = self._s3.list_multipart_uploads(
                Bucket=self.bucket, Prefix=full)
        except Exception:
            return
        for upload in resp.get("Uploads") or []:
            if upload.get("Key") != full:
                continue
            try:
                self._s3.abort_multipart_upload(
                    Bucket=self.bucket, Key=full,
                    UploadId=upload["UploadId"])
            except Exception:  # noqa: S110 — best-effort abort of stale multipart upload
                pass

    def inventory_incomplete_uploads(
            self, *, prefix: str | None = None) -> dict:
        """List in-progress multipart uploads under the store prefix.

        Read-only. Used for recovery planning after interrupted large puts.
        """
        pref = self._key(prefix) if prefix else (
            f"{self.prefix}/" if self.prefix else "")
        uploads: list[dict] = []
        token = None
        while True:
            kwargs = {"Bucket": self.bucket}
            if pref:
                kwargs["Prefix"] = pref
            if token:
                kwargs["KeyMarker"] = token.get("KeyMarker")
                kwargs["UploadIdMarker"] = token.get("UploadIdMarker")
            resp = self._s3.list_multipart_uploads(**kwargs)
            for u in resp.get("Uploads") or []:
                uploads.append({
                    "key": u.get("Key"),
                    "upload_id": u.get("UploadId"),
                    "initiated": str(u.get("Initiated") or ""),
                    "storage_class": u.get("StorageClass"),
                })
            if not resp.get("IsTruncated"):
                break
            token = {
                "KeyMarker": resp.get("NextKeyMarker"),
                "UploadIdMarker": resp.get("NextUploadIdMarker"),
            }
            if not token["KeyMarker"]:
                break
        return {
            "ok": True,
            "backend": "s3",
            "bucket": self.bucket,
            "prefix": pref,
            "incomplete_count": len(uploads),
            "uploads": uploads,
            "note": (
                "Inventory only — use abort_stale_incomplete_uploads to "
                "cancel uploads older than a grace window."
            ),
        }

    def abort_stale_incomplete_uploads(
            self,
            *,
            max_age_s: float = 3600.0,
            prefix: str | None = None,
            dry_run: bool = True,
            now=None,
    ) -> dict:
        """Abort multipart uploads older than ``max_age_s`` (UTC).

        Default is dry-run. Never deletes completed objects — only
        abandons incomplete multipart sessions.
        """
        from datetime import datetime

        inv = self.inventory_incomplete_uploads(prefix=prefix)
        now_dt = now if now is not None else datetime.now(UTC)
        if getattr(now_dt, "tzinfo", None) is None:
            now_dt = now_dt.replace(tzinfo=UTC)
        stale = []
        kept = []
        for row in inv["uploads"]:
            initiated = row.get("initiated") or ""
            age_s = None
            try:
                # boto3 may return datetime already; str() path for mocks.
                if not isinstance(initiated, str) and hasattr(initiated, "timestamp"):
                    initiated_dt = initiated
                    if initiated_dt.tzinfo is None:
                        initiated_dt = initiated_dt.replace(tzinfo=UTC)
                else:
                    initiated_dt = datetime.fromisoformat(
                        str(initiated).replace("Z", "+00:00"))
                age_s = (now_dt - initiated_dt).total_seconds()
            except (TypeError, ValueError):
                age_s = None
            entry = {**row, "age_s": age_s}
            if age_s is None or age_s < float(max_age_s):
                kept.append(entry)
                continue
            stale.append(entry)
            if not dry_run:
                try:
                    self._s3.abort_multipart_upload(
                        Bucket=self.bucket,
                        Key=row["key"],
                        UploadId=row["upload_id"],
                    )
                    entry["aborted"] = True
                except Exception as exc:  # noqa: BLE001
                    entry["aborted"] = False
                    entry["error"] = str(exc)
            else:
                entry["aborted"] = False
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "max_age_s": float(max_age_s),
            "stale_count": len(stale),
            "kept_count": len(kept),
            "stale": stale,
            "kept": kept,
            "note": (
                "Aborts incomplete multipart sessions only — completed "
                "CAS objects and referenced artifacts are untouched."
            ),
        }

    def _delete_quiet(self, full: str) -> None:
        try:
            self._s3.delete_object(Bucket=self.bucket, Key=full)
        except Exception:  # noqa: S110 — best-effort delete; name says quiet
            pass

    @staticmethod
    def _is_not_found(exc: Exception) -> bool:
        """True only for genuine missing-object errors — auth, network,
        and throttling errors must propagate for retry classification."""
        try:
            from botocore.exceptions import ClientError
        except ImportError:
            return False
        if not isinstance(exc, ClientError):
            return False
        code = exc.response.get("Error", {}).get("Code", "")
        status = exc.response.get("ResponseMetadata", {}).get(
            "HTTPStatusCode")
        return code in ("NoSuchKey", "NoSuchBucket", "404", "NotFound") \
            or status == 404

    def get(self, ref: str | ObjectRef) -> bytes:
        key = self._parse(ref)
        try:
            return self._s3.get_object(Bucket=self.bucket,
                                       Key=key)["Body"].read()
        except Exception as exc:
            if self._is_not_found(exc):
                raise NotFoundError(f"object not found: {key}") from exc
            raise

    def get_key(self, key: str) -> bytes:
        """Fetch by content-addressed key (applies store prefix)."""
        full = self._key(key)
        try:
            return self._s3.get_object(Bucket=self.bucket,
                                       Key=full)["Body"].read()
        except Exception as exc:
            if self._is_not_found(exc):
                raise NotFoundError(f"object not found: {key}") from exc
            raise

    def get_range(self, ref: str | ObjectRef, start: int,
                  end: int) -> bytes:
        key = self._parse(ref)
        try:
            r = self._s3.get_object(Bucket=self.bucket, Key=key,
                                    Range=f"bytes={start}-{end}")
            return r["Body"].read()
        except Exception as exc:
            if self._is_not_found(exc):
                raise NotFoundError(f"object not found: {key}") from exc
            raise

    def exists(self, ref: str | ObjectRef) -> bool:
        key = self._parse(ref)
        try:
            self._s3.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def head(self, ref: str | ObjectRef) -> dict:
        key = self._parse(ref)
        try:
            h = self._s3.head_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise NotFoundError(f"object not found: {key}") from exc
        return {"size": h.get("ContentLength"),
                "etag": h.get("ETag", "").strip('"') or None,
                "content_type": h.get("ContentType")}

    def delete(self, ref: str | ObjectRef) -> None:
        key = self._parse(ref)
        self._s3.delete_object(Bucket=self.bucket, Key=key)


# ---------------- factory / ref resolution ----------------

def open_store(spec: str | None = None) -> ObjectStore:
    """spec: 'local:///abs/or/rel/path' | 's3://bucket[/prefix]' |
    's3://bucket@endpoint/prefix'. None -> MERIDIAN_STORE env or
    ./data/artifacts local store."""
    spec = spec or os.environ.get("MERIDIAN_STORE")
    if not spec:
        return LocalStore(Path("data") / "artifacts")
    if spec.startswith("local://"):
        path = spec[len("local://"):]
        if path.startswith("/") and len(path) > 2 and path[2] == ":":
            path = path[1:]  # file:///C:/... style
        return LocalStore(path)
    if spec.startswith("s3://"):
        rest = spec[5:]
        bucket, _, tail = rest.partition("/")
        endpoint = os.environ.get("MERIDIAN_S3_ENDPOINT")
        bucket_part, _, ep = bucket.partition("@")
        prefix = tail or os.environ.get("MERIDIAN_S3_PREFIX", "")
        return S3Store(bucket_part, prefix=prefix,
                       endpoint_url=endpoint or (f"http://{ep}" if ep else None),
                       region=os.environ.get("MERIDIAN_S3_REGION"),
                       access_key=os.environ.get("AWS_ACCESS_KEY_ID")
                       or os.environ.get("MERIDIAN_S3_ACCESS_KEY"),
                       secret_key=os.environ.get("AWS_SECRET_ACCESS_KEY")
                       or os.environ.get("MERIDIAN_S3_SECRET_KEY"))
    raise StoreError(f"unknown store spec {spec!r}")


def read_ref(locator: str) -> bytes:
    """Read an artifact by locator, dispatching on URI scheme.

    s3:// refs go through the configured S3 store; file:// and legacy
    absolute paths are read as local files (caller verifies sha256)."""
    if locator.startswith("s3://"):
        return open_store_from_locator(locator).get(locator)
    return _local_get(locator)


def _local_path(locator: str) -> Path:
    if not locator.startswith("file://"):
        return Path(locator)
    from urllib.request import url2pathname
    from urllib.parse import urlparse
    return Path(url2pathname(urlparse(locator).path))


def _local_get(locator: str) -> bytes:
    p = _local_path(locator)
    if not p.is_file():
        raise NotFoundError(f"object not found: {locator}")
    return p.read_bytes()


def open_store_from_locator(locator: str) -> ObjectStore:
    """Pick a store able to read a given locator."""
    if locator.startswith("s3://"):
        rest = locator[5:]
        bucket = rest.split("/", 1)[0]
        prefix = os.environ.get("MERIDIAN_S3_PREFIX", "")
        return S3Store(bucket, prefix=prefix,
                       endpoint_url=os.environ.get("MERIDIAN_S3_ENDPOINT"),
                       region=os.environ.get("MERIDIAN_S3_REGION"),
                       access_key=os.environ.get("AWS_ACCESS_KEY_ID")
                       or os.environ.get("MERIDIAN_S3_ACCESS_KEY"),
                       secret_key=os.environ.get("AWS_SECRET_ACCESS_KEY")
                       or os.environ.get("MERIDIAN_S3_SECRET_KEY"))
    # local: any path works via plain file reads; return a store rooted at /
    return LocalStore(Path(locator).anchor or "/")
