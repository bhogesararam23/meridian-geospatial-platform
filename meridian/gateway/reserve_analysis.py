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


def summarize_trial(trial: dict) -> dict:
    """Compare a scratch-DB trial JSON against the analytical model.

    Expects keys from ``ratelimit_reserve_workers`` (allowed/denied/
    workers/per_worker/limit/reserve). Does not change production defaults.
    """
    if not isinstance(trial, dict):
        return {"ok": False, "error": "trial must be a mapping"}
    workers = int(trial.get("workers") or 0)
    rpw = int(trial.get("per_worker") or trial.get("requests_per_worker") or 0)
    limit = int(trial.get("limit") or 0)
    reserve = int(trial.get("reserve") or 1)
    allowed = int(trial.get("allowed") or 0)
    denied = int(trial.get("denied") or 0)
    model = multi_worker_claim_model(
        rpw, workers=workers, reserve=reserve, limit=limit)
    fair = model["fair_share_floor"]
    worker_rows = trial.get("worker_results") or []
    worker_allowed = [
        int(w.get("allowed") or 0)
        for w in worker_rows
        if isinstance(w, dict)
    ]
    imbalance = None
    fairness = None
    if worker_allowed:
        imbalance = max(worker_allowed) - min(worker_allowed)
        fairness = fairness_score(worker_allowed, fair_share_floor=fair)
    return {
        "ok": True,
        "trial": {
            "workers": workers,
            "per_worker": rpw,
            "limit": limit,
            "reserve": reserve,
            "allowed": allowed,
            "denied": denied,
            "db_count": trial.get("db_count"),
            "ok_strict": trial.get("ok_strict"),
        },
        "model": model,
        "allowed_matches_limit": allowed == limit,
        "denied_matches_model": denied == model["denied"],
        "worker_allowed": worker_allowed,
        "worker_imbalance": imbalance,
        "fairness": fairness,
        "fair_share_floor": fair,
        "production_default_unchanged": True,
        "note": (
            "Trial vs analytical comparison only — db_count semantics may "
            "differ from claim upserts; do not enable reserve>1 in production "
            "without owner approval."
        ),
    }


def abuse_burst_model(
        *,
        limit: int,
        reserve: int,
        attacker_workers: int,
        honest_workers: int = 0,
        requests_per_worker: int = 100,
) -> dict:
    """Analytical burst capacity when attackers race for reserve claims.

    Does not change production defaults. Illustrates how reserve>1 can
    amplify a single claim into a local burst before the shared counter
    catches up — useful for abuse-protection design discussions.
    """
    lim = max(0, int(limit))
    r = max(1, int(reserve))
    atk = max(0, int(attacker_workers))
    hon = max(0, int(honest_workers))
    rpw = max(0, int(requests_per_worker))
    # Worst case: each attacker worker obtains one full reserve claim
    # before others observe exhaustion (simplified race model).
    attacker_burst = min(lim, atk * r)
    remaining = max(0, lim - attacker_burst)
    honest_share = remaining  # residual after attacker burst
    return {
        "ok": True,
        "limit": lim,
        "reserve": r,
        "attacker_workers": atk,
        "honest_workers": hon,
        "requests_per_worker": rpw,
        "attacker_burst_capacity": attacker_burst,
        "residual_for_honest": honest_share,
        "attacker_burst_fraction": (
            round(attacker_burst / lim, 6) if lim else None
        ),
        "production_default_unchanged": True,
        "note": (
            "Simplified race model — not a live attack simulation; "
            "production MERIDIAN_RATELIMIT_RESERVE stays 1 until approved."
        ),
    }


def fairness_score(
        worker_allowed: list[int],
        *,
        fair_share_floor: int | None = None,
) -> dict:
    """Score multi-worker allowance imbalance (0..1, higher is fairer).

    Pure analytics — does not change production reserve defaults.
    """
    if not worker_allowed:
        return {
            "ok": False,
            "error": "worker_allowed required",
            "score": None,
        }
    vals = [max(0, int(v)) for v in worker_allowed]
    total = sum(vals)
    n = len(vals)
    if total == 0 or n < 2:
        return {
            "ok": True,
            "score": 1.0 if total == 0 else None,
            "workers": n,
            "imbalance": 0 if n else None,
            "note": "Trivial fairness (empty or single worker)",
        }
    imb = max(vals) - min(vals)
    # Normalize imbalance by mean allowance (cap at 1).
    mean = total / n
    raw = 1.0 - min(1.0, imb / mean) if mean > 0 else 0.0
    below_floor = None
    if fair_share_floor is not None:
        floor = max(0, int(fair_share_floor))
        below_floor = sum(1 for v in vals if v < floor)
    return {
        "ok": True,
        "score": round(raw, 6),
        "workers": n,
        "imbalance": imb,
        "mean_allowed": round(mean, 6),
        "workers_below_fair_share_floor": below_floor,
        "fair_share_floor": fair_share_floor,
        "note": (
            "Analytical fairness only — multi-worker imbalance is expected "
            "under reserve>1; production default stays 1."
        ),
    }
