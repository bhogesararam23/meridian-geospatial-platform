"""Analytical helpers for ADR-0015 rate-limit reservation sizing.

Pure functions — no database. Used to compare reserve=1/4/8 write
amplification before running scratch-DB trials. Does not change
production defaults.
"""
from __future__ import annotations


def expected_db_claims(allowed: int, reserve: int) -> int:
    """Minimum DB claim upserts to grant ``allowed`` permits.

    Each claim of size ``reserve`` yields up to ``reserve`` local permits.
    """
    r = max(1, int(reserve))
    a = max(0, int(allowed))
    return (a + r - 1) // r if a else 0


def write_amplification(allowed: int, reserve: int) -> float:
    """DB claims per allowed request (1.0 at reserve=1)."""
    a = max(0, int(allowed))
    if a == 0:
        return 0.0
    return expected_db_claims(a, reserve) / a


def compare_reserves(allowed: int, reserves: list[int] | None = None) -> dict:
    """Compare reserve sizes for a fixed allowed count."""
    reserves = reserves or [1, 4, 8, 16]
    rows = []
    for r in reserves:
        rows.append({
            "reserve": r,
            "db_claims": expected_db_claims(allowed, r),
            "write_amplification": write_amplification(allowed, r),
            "max_local_burst": r,
        })
    return {
        "allowed": allowed,
        "rows": rows,
        "note": (
            "Analytical only; multi-worker fairness requires scratch-DB "
            "trial (ratelimit_reserve_workers.py). Production default stays 1."
        ),
    }
