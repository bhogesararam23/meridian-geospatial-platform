"""Acquisition eligibility policy — fail-closed gate before any download.

A dataset card is acquisition-eligible only when ALL hold:
- admission_status in {accepted, accepted_with_restrictions}
- evaluation_only is not true
- licence_domain in {open, sharealike}   (restricted/unclassified/osm never eligible)
- licence.verification.status == "verified" AND evaluation_status == "verified"
  OR (for per-unit scoped cards only, licence.scope == "asset"):
     both are "rule_admitted" with rule_version, observed_at/evaluated_at,
     and non-expired expires_at (#56)
- access.availability == "available"
- access.auth_required == "none"         (M1 supports anonymous fetch only)
- access.landing_page or download_urls declared (engine picks concrete URLs)
- ≥1 evidence entry with result "ok" supporting "licence" (mirrors registry_check)
- accepted_with_restrictions ⇒ non-empty licence.restrictions[]
"""
from __future__ import annotations

from datetime import datetime, timezone

ELIGIBLE_ADMISSION = {"accepted", "accepted_with_restrictions"}
ELIGIBLE_DOMAINS = {"open", "sharealike"}


def _parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    s = str(value).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class PolicyDenied(Exception):
    def __init__(self, dataset_id: str, reasons: list[str]):
        self.dataset_id = dataset_id
        self.reasons = reasons
        super().__init__(f"acquisition denied for {dataset_id}: {'; '.join(reasons)}")


def check_eligibility(card: dict, *, now: datetime | None = None) -> list[str]:
    """Return list of denial reasons; empty list means eligible."""
    reasons = []
    if card.get("admission_status") not in ELIGIBLE_ADMISSION:
        reasons.append(f"admission_status={card.get('admission_status')!r} not in {sorted(ELIGIBLE_ADMISSION)}")
    if card.get("evaluation_only"):
        reasons.append("evaluation_only=true (licence-domain isolation)")
    if card.get("licence_domain") not in ELIGIBLE_DOMAINS:
        reasons.append(f"licence_domain={card.get('licence_domain')!r} not acquirable")
    lic = card.get("licence") or {}
    ver_block = lic.get("verification") or {}
    ver = ver_block.get("status")
    eval_stat = card.get("evaluation_status")
    if ver == "rule_admitted" or eval_stat == "rule_admitted":
        if lic.get("scope") != "asset":
            reasons.append(
                f"rule_admitted is only permitted for per-unit asset scope (got scope={lic.get('scope')!r})")
        if ver != "rule_admitted":
            reasons.append(f"licence verification status={ver!r} mismatches evaluation_status='rule_admitted'")
        if eval_stat != "rule_admitted":
            reasons.append(f"evaluation_status={eval_stat!r} mismatches licence verification 'rule_admitted'")
        if not ver_block.get("rule_version"):
            reasons.append("rule_admitted requires licence.verification.rule_version")
        if not (ver_block.get("observed_at") or ver_block.get("evaluated_at")):
            reasons.append("rule_admitted requires evidence observation timestamp")
        exp = _parse_iso_utc(ver_block.get("expires_at"))
        if exp is not None:
            ref = now if now is not None else datetime.now(timezone.utc)
            if ref.tzinfo is None:
                ref = ref.replace(tzinfo=timezone.utc)
            if ref >= exp:
                reasons.append(f"rule_admitted evidence expired at {ver_block.get('expires_at')}")
    else:
        if ver != "verified":
            reasons.append(f"licence verification status={ver!r}")
        if eval_stat != "verified":
            reasons.append(f"evaluation_status={eval_stat!r}")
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
