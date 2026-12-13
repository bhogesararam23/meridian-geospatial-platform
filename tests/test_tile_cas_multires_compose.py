#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.cas_multires_compose import compose_cas_multires  # noqa: E402


class CasMultiresComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_cas_multires(
            release_id="rel-1",
            tileset_id="ts-eval",
            digests=["aabbcc"],
            min_zoom=0,
            max_zoom=1,
            west=-1.0,
            south=-1.0,
            east=1.0,
            north=1.0,
        )
        self.assertFalse(out["activated"])
        self.assertFalse(out["digests_invented"])
        self.assertFalse(out["executed"])


if __name__ == "__main__":
    unittest.main()
