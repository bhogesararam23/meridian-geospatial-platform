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
