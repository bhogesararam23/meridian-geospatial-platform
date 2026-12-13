"""Rust coarsen-cells CLI vs Python zoom rollup."""
from __future__ import annotations

import json
import subprocess
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


def _coarsen_py(cells: dict[tuple[int, int], int]) -> dict[tuple[int, int], int]:
    out: Counter[tuple[int, int]] = Counter()
    for (x, y), n in cells.items():
        out[(x // 2, y // 2)] += n
    return dict(out)


class CoarsenCellsParityTest(unittest.TestCase):
    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        cells = {
            (0, 0): 1,
            (1, 0): 2,
            (0, 1): 3,
            (1, 1): 4,
            (2, 2): 5,
        }
        py = _coarsen_py(cells)
        payload = json.dumps([
            {"x": x, "y": y, "count": n} for (x, y), n in cells.items()
        ])
        proc = subprocess.run(
            [str(bin_path), "coarsen-cells"],
            input=payload, check=True, capture_output=True, text=True)
        out = json.loads(proc.stdout)
        rust = {(c["x"], c["y"]): c["count"] for c in out["cells"]}
        self.assertEqual(rust, py)
        self.assertEqual(out["features"], sum(py.values()))


if __name__ == "__main__":
    unittest.main()
