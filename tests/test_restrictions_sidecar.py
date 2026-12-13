#!/usr/bin/env python3
"""Package → Rust restriction sidecar export."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing.restrictions_sidecar import (  # noqa: E402
    restrictions_from_package_payload,
    write_restrictions_sidecar,
)


class RestrictionsSidecarTest(unittest.TestCase):
    def test_empty_package(self):
        self.assertEqual(restrictions_from_package_payload({}), [])

    def test_roundtrip_file(self):
        payload = {
            "restrictions": [
                [1, 10, 11, "no_straight_on"],
                [2, 20, 21, "no_left_turn"],
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "g.restrictions.json"
            n = write_restrictions_sidecar(payload, path)
            self.assertEqual(n, 2)
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["restrictions"][0], [1, 10, 11, "no_straight_on"])


if __name__ == "__main__":
    unittest.main()
