#!/usr/bin/env python3
"""Parity: Go meridian-hash CLI vs Python hashlib.sha256."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _binary() -> Path | None:
    env = os.environ.get("MERIDIAN_HASH_BIN")
    if env:
        p = Path(env)
        return p if p.is_file() else None
    candidates = [
        ROOT / "native/go/meridian-hash/meridian-hash.exe",
        ROOT / "native/go/meridian-hash/meridian-hash",
        ROOT / "native/go/meridian-hash/cmd/meridian-hash/meridian-hash.exe",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


@unittest.skipUnless(_binary() is not None, "meridian-hash binary not built")
class MeridianHashParityTest(unittest.TestCase):
    def test_file_parity(self):
        payload = b"meridian-hash-parity-" + os.urandom(64)
        py = hashlib.sha256(payload).hexdigest()
        with tempfile.NamedTemporaryFile(delete=False) as fh:
            fh.write(payload)
            path = fh.name
        try:
            out = subprocess.check_output(
                [str(_binary()), path], text=True).strip()
            got = json.loads(out)
            self.assertEqual(got["sha256"], py)
            self.assertEqual(got["size_bytes"], len(payload))
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
