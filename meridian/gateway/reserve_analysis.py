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


def multi_worker_claim_model(
        requests_per_worker: int,
        *,
        workers: int,
        reserve: int,
        limit: int,
) -> dict:
    """Estimate claim pressure when N workers share one limit.

    Assumes each worker independently grants ``requests_per_worker``
    successful permits until the shared limit is exhausted. Does not
    simulate races — use scratch-DB trials for that.
    """
    w = max(1, int(workers))
    rpw = max(0, int(requests_per_worker))
    lim = max(0, int(limit))
    total_demand = w * rpw
    granted = min(total_demand, lim)
    denied = total_demand - granted
    claims = expected_db_claims(granted, reserve)
    # Ideal fair share if the window grants evenly (research bound).
    fair_each = granted // w
    remainder = granted % w
    return {
        "workers": w,
        "requests_per_worker": rpw,
        "reserve": max(1, int(reserve)),
        "limit": lim,
        "total_demand": total_demand,
        "granted": granted,
        "denied": denied,
        "db_claims": claims,
        "write_amplification": (claims / granted) if granted else 0.0,
        "fair_share_floor": fair_each,
        "fair_share_remainder": remainder,
        "max_local_burst_per_claim": max(1, int(reserve)),
        "note": (
            "Analytical bound only — fairness under concurrent upserts "
            "requires scratch-DB trial. Production MERIDIAN_RATELIMIT_RESERVE "
            "default stays 1."
        ),
    }


def compare_worker_reserves(
        *,
        workers: int,
        requests_per_worker: int,
        limit: int,
        reserves: list[int] | None = None,
) -> dict:
    """Compare reserve sizes under a fixed multi-worker demand pattern."""
    reserves = reserves or [1, 4, 8, 16]
    rows = [
        multi_worker_claim_model(
            requests_per_worker,
            workers=workers,
            reserve=r,
            limit=limit,
        )
        for r in reserves
    ]
    return {
        "workers": workers,
        "requests_per_worker": requests_per_worker,
        "limit": limit,
        "rows": rows,
        "note": (
            "Compare write amplification across reserves; do not change "
            "production default without scratch-DB evidence + owner approval."
        ),
    }
