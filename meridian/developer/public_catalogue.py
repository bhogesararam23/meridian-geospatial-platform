"""Public dataset catalogue filtering for external developers.

Filters caller-supplied dataset cards into a public catalogue view.
Never invents licence status, admission, or evaluation_only flags.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


PUBLIC_ADMISSION = frozenset({
    "admitted",
    "admitted_pilot",
    "public",
})


def filter_public_cards(
        cards: Sequence[Mapping],
        *,
        include_evaluation_only: bool = False,
) -> dict:
    """Return cards safe to list in a public developer catalogue.

    Requires each card to declare ``dataset_id`` and ``admission_status``.
    Cards with ``evaluation_only=True`` are excluded unless explicitly
    included (still never marked product-publishable).
    """
    public = []
    excluded = []
    for raw in cards:
        if not isinstance(raw, Mapping):
            excluded.append({"reason": "not_mapping"})
            continue
        did = str(raw.get("dataset_id") or raw.get("id") or "").strip()
        status = str(raw.get("admission_status") or "").strip().lower()
        eval_only = raw.get("evaluation_only") is True
        if not did:
            excluded.append({"reason": "missing_dataset_id"})
            continue
        if not status:
            excluded.append({
                "dataset_id": did,
                "reason": "missing_admission_status",
            })
            continue
        if status not in PUBLIC_ADMISSION:
            excluded.append({
                "dataset_id": did,
                "reason": f"admission_status={status}",
            })
            continue
        if eval_only and not include_evaluation_only:
            excluded.append({
                "dataset_id": did,
                "reason": "evaluation_only",
            })
            continue
        public.append({
            "dataset_id": did,
            "admission_status": status,
            "evaluation_only": eval_only,
            "title": raw.get("title") or raw.get("name"),
            "license": raw.get("license") or raw.get("licence"),
            "geographic_scope": raw.get("geographic_scope"),
            "product_publishable": False if eval_only else bool(
                raw.get("product_publishable") is True),
        })
    return {
        "ok": True,
        "public_count": len(public),
        "excluded_count": len(excluded),
        "datasets": public,
        "excluded": excluded,
        "include_evaluation_only": bool(include_evaluation_only),
        "note": (
            "Public catalogue filter only — does not admit datasets or "
            "override licence cards; evaluation_only never product_publishable."
        ),
    }


def catalogue_document(
        cards: Sequence[Mapping],
        *,
        include_evaluation_only: bool = False,
        api_base: str | None = None,
) -> dict:
    """Wrap ``filter_public_cards`` as a developer-facing document."""
    filtered = filter_public_cards(
        cards, include_evaluation_only=include_evaluation_only)
    return {
        "ok": filtered["ok"],
        "api_base": api_base,
        "dataset_count": filtered["public_count"],
        "datasets": filtered["datasets"],
        "excluded_count": filtered["excluded_count"],
        "note": filtered["note"],
    }
