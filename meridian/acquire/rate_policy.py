"""Policy-driven acquire rate tables (Python authoritative).

Builds a JSON rate table consumed by ``meridian-acquire worker
--rate-table``. Does not bypass dataset eligibility — rates only
throttle after policy admits a download.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from collections.abc import Mapping


DEFAULT_RATE_PER_SEC = 2.0


def rate_from_card(card: Mapping[str, Any] | None,
                   *,
                   default: float = DEFAULT_RATE_PER_SEC) -> float:
    """Resolve tokens/sec from a dataset card's ``access`` hints.

    Recognized optional fields (first wins):
    - ``access.rate_limit_per_sec``
    - ``access.download_rate_per_sec``
    - ``acquire.rate_per_sec``
    """
    if not card:
        return float(default)
    access = card.get("access") or {}
    for key in ("rate_limit_per_sec", "download_rate_per_sec"):
        raw = access.get(key)
        if raw is not None:
            try:
                v = float(raw)
            except (TypeError, ValueError):
                continue
            if v > 0:
                return v
    acq = card.get("acquire") or {}
    raw = acq.get("rate_per_sec")
    if raw is not None:
        try:
            v = float(raw)
        except (TypeError, ValueError):
            v = 0.0
        if v > 0:
            return v
    return float(default)


def build_rate_table(
        cards: Mapping[str, Mapping[str, Any]] | list[Mapping[str, Any]],
        *,
        default: float = DEFAULT_RATE_PER_SEC,
) -> dict:
    """Return ``{"default": …, "datasets": {dataset_id: rate}}``."""
    datasets: dict[str, float] = {}
    if isinstance(cards, Mapping):
        items = list(cards.values())
    else:
        items = list(cards)
    for card in items:
        dsid = str(card.get("dataset_id") or "").strip()
        if not dsid:
            continue
        datasets[dsid] = rate_from_card(card, default=default)
    return {"default": float(default), "datasets": datasets}


def write_rate_table(table: Mapping[str, Any], path: str | Path) -> Path:
    """Write a rate table JSON file for the Go worker."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "default": float(table.get("default") or DEFAULT_RATE_PER_SEC),
        "datasets": {
            str(k): float(v)
            for k, v in (table.get("datasets") or {}).items()
            if float(v) > 0
        },
    }
    p.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                 encoding="utf-8")
    return p
