"""Cross-stack Web Mercator tile lon/lat AABB: Python ↔ Rust ↔ renderer JS."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.region.subset import tile_bounds_deg  # noqa: E402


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


def _node() -> str | None:
    return shutil.which("node")


class TileBoundsCrossStackTest(unittest.TestCase):
    def test_python_rust_js_agree(self):
        geo = _geo_bin()
        node = _node()
        if geo is None:
            self.skipTest("meridian-geo binary not built")
        if node is None:
            self.skipTest("node not on PATH")
        cases = [(0, 0, 0), (1, 0, 1), (8, 130, 80)]
        js_script = ROOT / "renderer" / "src" / "mercator.js"
        for z, x, y in cases:
            py = tile_bounds_deg(z, x, y)
            rust = json.loads(subprocess.check_output(
                [str(geo), "tile-bounds",
                 "--zoom", str(z), "--x", str(x), "--y", str(y)],
                text=True))
            # Dynamic import of ESM mercator helper.
            js = subprocess.check_output(
                [node, "--input-type=module", "-e",
                 f"import {{ tileLonLatBounds }} from "
                 f"'file:///{js_script.as_posix()}'; "
                 f"console.log(JSON.stringify(tileLonLatBounds({z},{x},{y})))"],
                text=True)
            j = json.loads(js)
            self.assertAlmostEqual(py[0], rust["west"], places=9, msg=(z, x, y))
            self.assertAlmostEqual(py[1], rust["south"], places=9, msg=(z, x, y))
            self.assertAlmostEqual(py[2], rust["east"], places=9, msg=(z, x, y))
            self.assertAlmostEqual(py[3], rust["north"], places=9, msg=(z, x, y))
            self.assertAlmostEqual(py[0], j[0], places=9, msg=(z, x, y, "js"))
            self.assertAlmostEqual(py[1], j[1], places=9, msg=(z, x, y, "js"))
            self.assertAlmostEqual(py[2], j[2], places=9, msg=(z, x, y, "js"))
            self.assertAlmostEqual(py[3], j[3], places=9, msg=(z, x, y, "js"))


if __name__ == "__main__":
    unittest.main()
