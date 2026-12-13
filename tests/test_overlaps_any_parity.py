"""Python overlaps_any vs Rust overlaps-any CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import overlaps_any, split_lonlat_bbox  # noqa: E402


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


class OverlapsAnyParityTest(unittest.TestCase):
    def test_python_touching_edge(self):
        self.assertTrue(overlaps_any((0.0, 0.0, 1.0, 1.0), [(1.0, 0.5, 2.0, 2.0)]))
        self.assertFalse(overlaps_any((0.0, 0.0, 1.0, 1.0), [(1.1, 0.5, 2.0, 2.0)]))
        self.assertFalse(overlaps_any((0.0, 0.0, 1.0, 1.0), []))

    def test_antimeridian_split_boxes(self):
        boxes = split_lonlat_bbox(170.0, -10.0, -170.0, 10.0)
        self.assertTrue(overlaps_any((175.0, -1.0, 176.0, 1.0), boxes))
        self.assertTrue(overlaps_any((-175.0, -1.0, -174.0, 1.0), boxes))
        self.assertFalse(overlaps_any((0.0, -1.0, 1.0, 1.0), boxes))

    def test_rust_cli_parity(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        cases = [
            ((0.0, 0.0, 1.0, 1.0), [(1.0, 0.5, 2.0, 2.0)]),
            ((0.0, 0.0, 1.0, 1.0), [(1.1, 0.5, 2.0, 2.0)]),
            ((175.0, -1.0, 176.0, 1.0), list(split_lonlat_bbox(170.0, -10.0, -170.0, 10.0))),
            ((0.0, -1.0, 1.0, 1.0), list(split_lonlat_bbox(170.0, -10.0, -170.0, 10.0))),
        ]
        for doc, boxes in cases:
            expect = overlaps_any(doc, boxes)
            payload = {"doc": list(doc), "boxes": [list(b) for b in boxes]}
            proc = subprocess.run(
                [str(bin_path), "overlaps-any"],
                input=json.dumps(payload), check=True, capture_output=True, text=True)
            rust = json.loads(proc.stdout)
            self.assertEqual(rust["overlaps"], expect, msg=payload)


if __name__ == "__main__":
    unittest.main()
