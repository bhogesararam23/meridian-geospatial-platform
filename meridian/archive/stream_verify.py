"""Streaming integrity helpers for large CAS artifacts.

Re-hashes without loading the full object into memory. Does not delete
or modify blobs.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import BinaryIO


def sha256_stream(stream: BinaryIO, *, chunk: int = 1024 * 1024) -> tuple[str, int]:
    """Hash a readable binary stream; return (hex digest, byte count)."""
    if chunk < 1:
        raise ValueError("chunk must be >= 1")
    h = hashlib.sha256()
    total = 0
    while True:
        block = stream.read(chunk)
        if not block:
            break
        h.update(block)
        total += len(block)
    return h.hexdigest(), total


def sha256_path(path: str | Path, *, chunk: int = 1024 * 1024) -> tuple[str, int]:
    """Stream-hash a filesystem path."""
    p = Path(path)
    with open(p, "rb") as fh:
        return sha256_stream(fh, chunk=chunk)


def verify_path(path: str | Path, expected_sha256: str, *,
                chunk: int = 1024 * 1024) -> dict:
    """Compare streaming digest to an expected hex SHA-256."""
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise ValueError("expected_sha256 must be 64 hex chars")
    digest, size = sha256_path(path, chunk=chunk)
    return {
        "ok": digest == expected_sha256.lower(),
        "path": str(path),
        "sha256": digest,
        "expected": expected_sha256.lower(),
        "size_bytes": size,
        "chunk": chunk,
    }


def sha256_range(
        path: str | Path,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk: int = 1024 * 1024,
) -> tuple[str, int]:
    """Stream-hash a byte range of a file (partial / resume verification).

    ``length`` None means through EOF. Does not modify the file.
    """
    if offset < 0:
        raise ValueError("offset must be >= 0")
    if length is not None and length < 0:
        raise ValueError("length must be >= 0")
    if chunk < 1:
        raise ValueError("chunk must be >= 1")
    p = Path(path)
    h = hashlib.sha256()
    total = 0
    with open(p, "rb") as fh:
        fh.seek(offset)
        remaining = length
        while True:
            to_read = chunk if remaining is None else min(chunk, remaining)
            if to_read == 0:
                break
            block = fh.read(to_read)
            if not block:
                break
            h.update(block)
            total += len(block)
            if remaining is not None:
                remaining -= len(block)
                if remaining <= 0:
                    break
    return h.hexdigest(), total


def verify_prefix(
        path: str | Path,
        expected_sha256: str,
        *,
        length: int,
        chunk: int = 1024 * 1024,
) -> dict:
    """Verify the first ``length`` bytes against an expected digest.

    Useful for interrupted multipart / truncated download detection when
    the full object digest is not yet available.
    """
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise ValueError("expected_sha256 must be 64 hex chars")
    if length < 1:
        raise ValueError("length must be >= 1")
    digest, size = sha256_range(path, offset=0, length=length, chunk=chunk)
    return {
        "ok": digest == expected_sha256.lower() and size == length,
        "path": str(path),
        "sha256": digest,
        "expected": expected_sha256.lower(),
        "prefix_length": length,
        "hashed_bytes": size,
        "truncated": size < length,
        "chunk": chunk,
        "note": (
            "Prefix integrity only — not a full-object CAS verify; "
            "use verify_path for complete digests."
        ),
    }


def multipart_resume_status(
        path: str | Path,
        *,
        expected_size: int,
        expected_sha256: str | None = None,
        prefix_sha256: str | None = None,
        prefix_length: int | None = None,
        chunk: int = 1024 * 1024,
) -> dict:
    """Assess an interrupted multipart / truncated download for resume.

    Does not modify the file. Reports whether the local object is complete,
    truncated (resumeable), or mismatched. Optional prefix digest checks
    the first ``prefix_length`` bytes when a full digest is not yet known.
    """
    if expected_size < 1:
        raise ValueError("expected_size must be >= 1")
    p = Path(path)
    if not p.is_file():
        return {
            "ok": False,
            "complete": False,
            "resumeable": False,
            "path": str(p),
            "local_size": 0,
            "expected_size": int(expected_size),
            "reason": "missing_file",
            "note": "Multipart resume assessment only — does not fetch or delete.",
        }
    local = p.stat().st_size
    complete = local == int(expected_size)
    truncated = local < int(expected_size)
    oversized = local > int(expected_size)
    prefix_rep = None
    if prefix_sha256 is not None:
        plen = int(prefix_length if prefix_length is not None else min(local, expected_size))
        if plen < 1:
            prefix_rep = {"ok": False, "reason": "empty_local"}
        else:
            prefix_rep = verify_prefix(
                p, prefix_sha256, length=min(plen, local), chunk=chunk)
    full_rep = None
    if complete and expected_sha256 is not None:
        full_rep = verify_path(p, expected_sha256, chunk=chunk)
    ok = (
        complete
        and (full_rep is None or full_rep.get("ok"))
        and (prefix_rep is None or prefix_rep.get("ok") or not truncated)
    )
    if truncated and prefix_rep is not None:
        ok = bool(prefix_rep.get("ok"))
    return {
        "ok": bool(ok) if complete or truncated else False,
        "complete": complete,
        "truncated": truncated,
        "oversized": oversized,
        "resumeable": truncated and not oversized and (
            prefix_rep is None or bool(prefix_rep.get("ok"))
        ),
        "path": str(p),
        "local_size": int(local),
        "expected_size": int(expected_size),
        "bytes_remaining": max(0, int(expected_size) - int(local)),
        "prefix_verify": prefix_rep,
        "full_verify": full_rep,
        "note": (
            "Multipart resume assessment only — does not fetch, append, "
            "or delete; use range GET + put_stream after verification."
        ),
    }
