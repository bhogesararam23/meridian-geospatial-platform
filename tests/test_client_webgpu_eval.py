#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.webgpu_eval import evaluate_webgpu  # noqa: E402


class WebgpuEvalTest(unittest.TestCase):
    def test_retains_webgl2(self):
        out = evaluate_webgpu(
            measured_benefit=True,
            evidence_refs=["bench://webgpu"],
            fps_delta=5.0,
        )
        self.assertFalse(out["adopt"])
        self.assertFalse(out["scaffolded"])
        self.assertFalse(out["rewrite_webgl2"])
        self.assertFalse(out["benefit_invented"])


if __name__ == "__main__":
    unittest.main()
