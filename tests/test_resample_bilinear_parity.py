"""Numpy-style bilinear resample vs Rust meridian-geo CLI."""
from __future__ import annotations

import json
import math
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _bilinear_py(src, src_h, src_w, out_h, out_w):
    def sample(r, c):
        rr = max(0, min(src_h - 1, r))
        cc = max(0, min(src_w - 1, c))
        return src[rr * src_w + cc]

    out = []
    for or_ in range(out_h):
        fy = (or_ + 0.5) * src_h / out_h - 0.5
        y0 = math.floor(fy)
        ty = fy - y0
        for oc in range(out_w):
            fx = (oc + 0.5) * src_w / out_w - 0.5
            x0 = math.floor(fx)
            tx = fx - x0
            v00 = sample(y0, x0)
            v10 = sample(y0, x0 + 1)
            v01 = sample(y0 + 1, x0)
            v11 = sample(y0 + 1, x0 + 1)
            if not all(math.isfinite(v) for v in (v00, v10, v01, v11)):
                out.append(float("nan"))
                continue
            a = v00 * (1 - tx) + v10 * tx
            b = v01 * (1 - tx) + v11 * tx
            out.append(a * (1 - ty) + b * ty)
    return out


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


class ResampleBilinearParityTest(unittest.TestCase):
    def test_identity_and_upsample(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        cases = [
            ([1.0, 2.0, 3.0, 4.0], 2, 2, 2, 2),
            ([1.0, 2.0, 3.0, 4.0], 2, 2, 3, 3),
            (list(range(16)), 4, 4, 8, 8),
        ]
        for src, sh, sw, oh, ow in cases:
            with self.subTest(out=(oh, ow)):
                py = _bilinear_py(src, sh, sw, oh, ow)
                proc = subprocess.run(
                    [str(bin_path), "resample-bilinear",
                     "--h", str(sh), "--w", str(sw),
                     "--out-h", str(oh), "--out-w", str(ow)],
                    input=json.dumps(src),
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)["values"]
                self.assertEqual(len(py), len(rust))
                for i, (a, b) in enumerate(zip(py, rust, strict=False)):
                    if math.isnan(a):
                        self.assertTrue(math.isnan(b), i)
                    else:
                        self.assertAlmostEqual(a, b, places=9, msg=i)


if __name__ == "__main__":
    unittest.main()
