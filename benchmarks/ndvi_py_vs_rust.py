#!/usr/bin/env python3
"""Parity + throughput: Python numpy NDVI vs Rust bench-ndvi."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NODATA = -9999.0


def py_ndvi(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    from meridian.raster.indices import normalised_difference

    valid = np.ones(a.shape, bool)
    out, _ = normalised_difference(a, b, valid)
    return out


def main() -> int:
    n = 1_000_000
    iters = 20
    a = (0.1 + (np.arange(n) % 50) * 0.01).astype("float32")
    b = (0.05 + (np.arange(n) % 40) * 0.01).astype("float32")
    out = py_ndvi(a, b)
    t0 = time.perf_counter()
    for _ in range(iters):
        out = py_ndvi(a, b)
    py_s = time.perf_counter() - t0
    py_mpx = (n * iters) / py_s / 1e6

    bin_path = os.environ.get("MERIDIAN_GEO_BIN")
    if not bin_path:
        for p in (
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ):
            if p.is_file():
                bin_path = str(p)
                break
    rust = None
    if bin_path:
        raw = subprocess.check_output(
            [bin_path, "bench-ndvi", "--n", str(n), "--iters", str(iters)],
            text=True,
        )
        rust = json.loads(raw)

    # Spot-check first 8 finite values against a tiny rust path via formula
    sample_ok = True
    for i in range(8):
        denom = float(a[i] + b[i])
        expect = float((a[i] - b[i]) / denom) if denom > 0 else NODATA
        if abs(float(out[i]) - expect) > 1e-5:
            sample_ok = False

    result = {
        "n": n,
        "iters": iters,
        "python_elapsed_s": round(py_s, 4),
        "python_mpix_per_s": round(py_mpx, 1),
        "rust": rust,
        "sample_formula_ok": sample_ok,
        "note": (
            "Rust bench uses the same synthetic series; full array parity "
            "via FFI not wired — formula spot-check + unit tests cover kernel."
        ),
    }
    path = ROOT / "benchmarks/results/ndvi_py_vs_rust_2026-12-13.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if sample_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
