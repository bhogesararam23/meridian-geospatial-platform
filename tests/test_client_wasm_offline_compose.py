#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.wasm_offline_compose import (  # noqa: E402
    compose_wasm_offline,
)


class WasmOfflineComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_wasm_offline(
            candidate_id="rust_wasm_decode",
            release_id="rel-1",
            tileset_id="ts-eval",
            artifacts=[{
                "digest": "abc",
                "bytes": 100,
                "kind": "mvt",
            }],
            max_bytes=10_000,
        )
        self.assertFalse(out["scaffold"])
        self.assertFalse(out["rewrite_webgl2"])
        self.assertFalse(out["activated"])


if __name__ == "__main__":
    unittest.main()
