"""Acquisition eligibility policy — fail-closed gate before any download.

A dataset card is acquisition-eligible only when ALL hold:
- admission_status in {accepted, accepted_with_restrictions}
- evaluation_only is not true
- licence_domain in {open, sharealike}   (restricted/unclassified/osm never eligible)
- licence.verification.status == "verified"
- evaluation_status == "verified"
- access.availability == "available"
- access.auth_required == "none"         (M1 supports anonymous fetch only)
- access.landing_page or download_urls declared (engine picks concrete URLs)
- ≥1 evidence entry with result "ok" supporting "licence" (mirrors registry_check)
- accepted_with_restrictions ⇒ non-empty licence.restrictions[]
"""
from __future__ import annotations

ELIGIBLE_ADMISSION = {"accepted", "accepted_with_restrictions"}
ELIGIBLE_DOMAINS = {"open", "sharealike"}


class PolicyDenied(Exception):
    def __init__(self, dataset_id: str, reasons: list[str]):
        self.dataset_id = dataset_id
        self.reasons = reasons
        super().__init__(f"acquisition denied for {dataset_id}: {'; '.join(reasons)}")


def check_eligibility(card: dict) -> list[str]:
    """Return list of denial reasons; empty list means eligible."""
    reasons = []
    dsid = card.get("dataset_id", "<unknown>")
    if card.get("admission_status") not in ELIGIBLE_ADMISSION:
        reasons.append(f"admission_status={card.get('admission_status')!r} not in {sorted(ELIGIBLE_ADMISSION)}")
    if card.get("evaluation_only"):
        reasons.append("evaluation_only=true (licence-domain isolation)")
    if card.get("licence_domain") not in ELIGIBLE_DOMAINS:
        reasons.append(f"licence_domain={card.get('licence_domain')!r} not acquirable")
    lic = card.get("licence") or {}
    ver = (lic.get("verification") or {}).get("status")
    if ver != "verified":
        reasons.append(f"licence verification status={ver!r}")
    if card.get("evaluation_status") != "verified":
        reasons.append(f"evaluation_status={card.get('evaluation_status')!r}")
    access = card.get("access") or {}
    if access.get("availability") != "available":
        reasons.append(f"availability={access.get('availability')!r}")
    if access.get("auth_required") != "none":
        reasons.append(f"auth_required={access.get('auth_required')!r} (M1 supports anonymous only)")
    if not access.get("landing_page") and not access.get("download_urls"):
        reasons.append("no landing_page or download_urls declared")
    # mirror registry_check fail-closed licence-evidence rules
    ev_ok = any(isinstance(e, dict) and e.get("result") == "ok"
                and "licence" in (e.get("supports") or [])
                for e in (card.get("evidence") or []))
    if not ev_ok:
        reasons.append("no evidence entry with result 'ok' supporting 'licence'")
    if card.get("admission_status") == "accepted_with_restrictions":
        if not (lic.get("restrictions") or []):
            reasons.append("accepted_with_restrictions requires licence.restrictions[]")
    return reasons


def is_eligible(card: dict) -> bool:
    return not check_eligibility(card)


def require_eligible(card: dict) -> None:
    reasons = check_eligibility(card)
    if reasons:
        raise PolicyDenied(card.get("dataset_id", "<unknown>"), reasons)
