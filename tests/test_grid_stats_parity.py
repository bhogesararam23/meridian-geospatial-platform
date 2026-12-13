"""Python finite min/max/mean vs Rust grid-stats CLI."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _stats_py(values):
    finite = [v for v in values if math.isfinite(v)]
    if not finite:
        return {"count": 0}
    return {
        "min": min(finite),
        "max": max(finite),
        "mean": sum(finite) / len(finite),
        "count": len(finite),
    }


def _geo_bin() -> Path | None:
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


# JSON null stands in for NaN (strict JSON; serde rejects bare NaN tokens).
CASES = [
    ([1.0, None, 3.0, 5.0], [1.0, float("nan"), 3.0, 5.0]),
    ([], []),
    ([None], [float("nan")]),
    ([-2.0, -1.0, 0.0, 1.0, 2.0], [-2.0, -1.0, 0.0, 1.0, 2.0]),
]


class GridStatsParityTest(unittest.TestCase):
    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for payload, py_vals in CASES:
            with self.subTest(n=len(payload)):
                py = _stats_py(py_vals)
                proc = subprocess.run(
                    [str(bin_path), "grid-stats"],
                    input=json.dumps(payload),
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertEqual(py["count"], rust["count"])
                if py["count"] == 0:
                    continue
                self.assertAlmostEqual(py["min"], rust["min"], places=12)
                self.assertAlmostEqual(py["max"], rust["max"], places=12)
                self.assertAlmostEqual(py["mean"], rust["mean"], places=12)


if __name__ == "__main__":
    unittest.main()
