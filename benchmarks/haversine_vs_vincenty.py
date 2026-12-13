#!/usr/bin/env python3
"""Compare mean-sphere haversine vs WGS84 Vincenty inverse (research).

Self-contained Vincenty (no geographiclib dependency). Documents ellipsoid
vs sphere error for ADR-0017 context. Does not change ranking.
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# WGS84
_A = 6_378_137.0
_F = 1 / 298.257_223_563
_B = _A * (1 - _F)


def _vincenty_inverse_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Classic Vincenty inverse distance (metres). Raises on non-convergence."""
    if (lon1, lat1) == (lon2, lat2):
        return 0.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    L = math.radians(lon2 - lon1)
    u1 = math.atan((1 - _F) * math.tan(phi1))
    u2 = math.atan((1 - _F) * math.tan(phi2))
    sin_u1, cos_u1 = math.sin(u1), math.cos(u1)
    sin_u2, cos_u2 = math.sin(u2), math.cos(u2)
    lam = L
    for _ in range(100):
        sin_lam, cos_lam = math.sin(lam), math.cos(lam)
        sin_sigma = math.hypot(
            cos_u2 * sin_lam,
            cos_u1 * sin_u2 - sin_u1 * cos_u2 * cos_lam)
        if sin_sigma == 0:
            return 0.0
        cos_sigma = sin_u1 * sin_u2 + cos_u1 * cos_u2 * cos_lam
        sigma = math.atan2(sin_sigma, cos_sigma)
        sin_alpha = cos_u1 * cos_u2 * sin_lam / sin_sigma
        cos2_alpha = 1 - sin_alpha * sin_alpha
        cos_2sigma_m = cos_sigma - 2 * sin_u1 * sin_u2 / cos2_alpha if cos2_alpha else 0.0
        c = _F / 16 * cos2_alpha * (4 + _F * (4 - 3 * cos2_alpha))
        lam_prev = lam
        lam = L + (1 - c) * _F * sin_alpha * (
            sigma + c * sin_sigma * (
                cos_2sigma_m + c * cos_sigma * (-1 + 2 * cos_2sigma_m * cos_2sigma_m)))
        if abs(lam - lam_prev) < 1e-12:
            break
    else:
        raise RuntimeError("Vincenty inverse did not converge")
    u2 = cos2_alpha * (_A * _A - _B * _B) / (_B * _B)
    a = 1 + u2 / 16384 * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)))
    b = u2 / 1024 * (256 + u2 * (-128 + u2 * (74 - 47 * u2)))
    d_sigma = b * sin_sigma * (
        cos_2sigma_m + b / 4 * (
            cos_sigma * (-1 + 2 * cos_2sigma_m * cos_2sigma_m)
            - b / 6 * cos_2sigma_m * (-3 + 4 * sin_sigma * sin_sigma)
            * (-3 + 4 * cos_2sigma_m * cos_2sigma_m)))
    return _B * a * (sigma - d_sigma)


def main() -> None:
    from meridian.search.rank import _haversine_m

    pairs = [
        ("de_ns", -75.55, 39.75, -75.52, 39.16),
        ("equator_1deg", 0.0, 0.0, 1.0, 0.0),
        ("high_lat", 10.0, 65.0, 11.0, 65.0),
        ("polar_75", 20.0, 75.0, 22.0, 75.0),
        ("transatlantic", -74.0, 40.7, -0.1, 51.5),
    ]
    rows = []
    t0 = time.perf_counter()
    for name, lon1, lat1, lon2, lat2 in pairs:
        hv = _haversine_m(lon1, lat1, lon2, lat2)
        vin = _vincenty_inverse_m(lon1, lat1, lon2, lat2)
        rows.append({
            "name": name,
            "haversine_m": hv,
            "vincenty_m": vin,
            "delta_m": hv - vin,
            "rel_err": (hv - vin) / vin if vin else 0.0,
        })
    elapsed = time.perf_counter() - t0
    out = {
        "date": date.today().isoformat(),
        "elapsed_s": round(elapsed, 4),
        "note": "Research only; search ranking retains mean-sphere haversine "
                "(ADR-0017 proposed). Do not switch without owner review.",
        "cases": rows,
        "max_abs_delta_m": max(abs(r["delta_m"]) for r in rows),
    }
    dest = ROOT / "benchmarks" / "results" / (
        f"haversine_vs_vincenty_{date.today().isoformat()}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"wrote {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
