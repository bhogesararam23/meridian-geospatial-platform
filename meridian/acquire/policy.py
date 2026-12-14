"""Acquisition eligibility policy — fail-closed gate before any download.

A dataset card is acquisition-eligible only when ALL hold:
- admission_status in {accepted, accepted_with_restrictions}
- evaluation_only is not true
- licence_domain in {open, sharealike}   (restricted/unclassified/osm never eligible)
- licence + evaluation provenance:
    * registry cards: licence.verification.status == "verified" AND
      evaluation_status == "verified"
    * per-unit rule-based cards (``admitted_unit`` present): verification
      status == "unverified", evaluation_status == "under_evaluation",
      basis == "rule_based", and evidence timestamps reflect the stored
      admission survey — see ``meridian.admission.units.METHOD``.
- access.availability == "available"
- access.auth_required == "none"         (M1 supports anonymous fetch only)
- access.landing_page or download_urls declared (engine picks concrete URLs)
- ≥1 evidence entry with result "ok" supporting "licence" (mirrors registry_check)
- accepted_with_restrictions ⇒ non-empty licence.restrictions[]
"""
from __future__ import annotations

from datetime import datetime, timezone

from ..admission.units import ADMISSION_MAX_AGE_DAYS, METHOD

ELIGIBLE_ADMISSION = {"accepted", "accepted_with_restrictions"}
ELIGIBLE_DOMAINS = {"open", "sharealike"}
RULE_BASED_BASIS = "rule_based"


def _days_since_iso_date(iso_date: str) -> float:
    try:
        d = datetime.strptime(str(iso_date)[:10], "%Y-%m-%d").replace(
            tzinfo=timezone.utc)
    except ValueError:
        return float(ADMISSION_MAX_AGE_DAYS) + 1.0
    return (datetime.now(timezone.utc) - d).total_seconds() / 86400.0


def _check_admitted_unit(card: dict, admitted: dict, lic: dict) -> list[str]:
    """Fail-closed rules for per-unit rule-based admission cards."""
    reasons: list[str] = []
    if admitted.get("basis") != RULE_BASED_BASIS:
        reasons.append(f"admitted_unit.basis={admitted.get('basis')!r}")
    if not admitted.get("unit_key"):
        reasons.append("admitted_unit.unit_key missing")
    if not admitted.get("index_sha256"):
        reasons.append("admitted_unit.index_sha256 missing")
    decided = admitted.get("decided_at")
    if not decided:
        reasons.append("admitted_unit.decided_at missing")
    elif _days_since_iso_date(str(decided)) > ADMISSION_MAX_AGE_DAYS:
        reasons.append(
            f"admitted_unit decision older than {ADMISSION_MAX_AGE_DAYS}d; re-survey required")
    ver = lic.get("verification") or {}
    if ver.get("status") != "unverified":
        reasons.append(
            "rule-based unit requires licence.verification.status='unverified' "
            f"(got {ver.get('status')!r})")
    if ver.get("method") != METHOD:
        reasons.append("licence.verification.method must describe rule-based admission")
    if decided and ver.get("evaluated_at") != decided:
        reasons.append(
            "licence.verification.evaluated_at must equal admitted_unit.decided_at")
    if card.get("evaluation_status") != "under_evaluation":
        reasons.append(
            "rule-based unit requires evaluation_status='under_evaluation' "
            f"(got {card.get('evaluation_status')!r})")
    for e in (card.get("evidence") or []):
        if not isinstance(e, dict):
            continue
        if e.get("result") == "ok" and "licence" in (e.get("supports") or []):
            if decided and e.get("checked_at") != decided:
                reasons.append(
                    "licence evidence checked_at must equal admission decided_at")
            break
    return reasons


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
    admitted = card.get("admitted_unit") or {}
    rule_based = isinstance(admitted, dict) and bool(admitted)
    ver = (lic.get("verification") or {}).get("status")
    if rule_based:
        reasons.extend(_check_admitted_unit(card, admitted, lic))
    else:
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
