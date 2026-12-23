"""Per-unit rights admission for datasets whose licence varies by unit.

geoBoundaries is not one licence: every country's boundary set carries the
licence of its national source. The dataset card's blanket "CC BY 4.0" is
therefore NOT evidence for any single boundary file. This module classifies
each unit from the licence the publisher declares for THAT unit, fail-closed:

  admitted     the declared licence is a recognised permissive/attribution
               or public-domain licence, the free-text detail does not
               contradict it, and the source is not OpenStreetMap-derived.
  quarantined  everything else. The reason is recorded and acquisition of
               the unit is refused.

What this is NOT: it is a rule-based reading of publisher-declared metadata,
not legal review and not independent verification of the upstream source's
own terms. The evidence row says so (`method`), and the admitted card it
produces is marked ``accepted_with_restrictions`` with the attribution duty.
"""
from __future__ import annotations

from datetime import datetime, timedelta, UTC
import hashlib
import json
import posixpath
import re
import urllib.parse
from collections.abc import Callable

from ..acquire.downloader import DownloadTooLarge, fetch_bytes

GEOBOUNDARIES_API = "https://www.geoboundaries.org/api/current/gbOpen"
GEOBOUNDARIES_INDEX_MAX_BYTES = 64 * 1024 * 1024
RULE_VERSION = "admission-rules/1.1"
DEFAULT_STALENESS_DAYS = 180
# verification_status values record_admissions will persist. Anything else is
# rejected: a rule-based survey must never mint a status the acquisition gate
# would read as independent verification (review #195 / I1-3).
_ALLOWED_VERIFICATION_STATUS = {"rule_admitted", "quarantined",
                                "independently_verified"}
METHOD = ("publisher-declared per-unit licence matched against an explicit "
          "allowlist (rule-based; not legal review)")

LICENCE_DOC_URLS: dict[str, str] = {
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/legalcode",
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/legalcode",
    "CC-BY-3.0": "https://creativecommons.org/licenses/by/3.0/legalcode",
    "CC-BY-3.0-IGO": "https://creativecommons.org/licenses/by/3.0/igo/legalcode",
    "CC-BY-2.5": "https://creativecommons.org/licenses/by/2.5/legalcode",
    "CC-BY-2.5-IN": "https://creativecommons.org/licenses/by/2.5/in/legalcode",
    "OGL-Canada-2.0": "https://open.canada.ca/en/open-government-licence-canada",
    "DL-DE-BY-2.0": "https://www.govdata.de/dl-de/by-2-0",
    "Etalab-2.0": "https://www.etalab.gouv.fr/licence-ouverte-open-licence",
}

# (regex on normalised licence text) -> (licence id, domain, attribution?)
# Order matters: the first match wins; ShareAlike/ODbL are tested BEFORE the
# generic "Creative Commons Attribution" rules so "Attribution-ShareAlike"
# is never read as plain attribution.
_RULES: list[tuple[str, str, str]] = [
    (r"open database licen[cs]e|\bodbl\b", "ODbL-1.0", "osm"),
    (r"share-?alike|\bby-sa\b", "CC-BY-SA", "sharealike"),
    (r"\bcc0\b|cc0 1\.0", "CC0-1.0", "open"),
    (r"^public domain", "PD", "open"),
    (r"intergovernmental|\bigo\b", "CC-BY-3.0-IGO", "open"),
    (r"attribution 4\.0|cc-?by 4\.0|creative commons v4", "CC-BY-4.0", "open"),
    (r"attribution 3\.0", "CC-BY-3.0", "open"),
    (r"attribution 2\.5 india", "CC-BY-2.5-IN", "open"),
    (r"attribution 2\.5", "CC-BY-2.5", "open"),
    (r"open government canada 2\.0", "OGL-Canada-2.0", "open"),
    (r"data licen[cs]e germany.*attribution.*2\.0", "DL-DE-BY-2.0", "open"),
    (r"etalab open licen[cs]e 2\.0", "Etalab-2.0", "open"),
]
# Terms that make a licence unusable for the open product whatever else the
# text says (word order varies: "Attribution-NonCommercial 4.0",
# "Attribution 4.0 NonCommercial", "CC BY-NC-ND").
_RESTRICTIVE = re.compile(r"non-?\s?commercial|no-?\s?deriv|\bnc\b|\bnd\b|by-nc|by-nd|"
                          r"research only|academic use|educational use", re.I)
# boundarySource spellings that mark OpenStreetMap lineage: "OpenStreetMap",
# "OSM", "Open Street Map", "openstreetmap.org", ... Matched on _norm() output
# (lowercased, whitespace collapsed); \b keeps "osm" inside longer words
# (e.g. "cosmographer") from false-positiving.
_OSM_SOURCE = re.compile(r"\bosm\b|open\s?street\s?map")
_TRIVIAL_DETAIL = {"", "nan", "n/a", "na", "none"}


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _match(text: str) -> tuple[str, str] | None:
    t = _norm(text)
    for rx, lid, dom in _RULES:
        if re.search(rx, t):
            return lid, dom
    return None


def classify_geoboundary(meta: dict) -> dict:
    """Decision for one geoBoundaries unit (one API metadata record)."""
    lic_text = (meta.get("boundaryLicense") or "").strip()
    detail = (meta.get("licenseDetail") or "").strip()
    source = (meta.get("boundarySource") or "").strip()
    out = {"unit_key": f"{meta.get('boundaryISO')}-{meta.get('boundaryType')}",
           "boundary_id": meta.get("boundaryID"),
           "licence_text": lic_text, "licence_detail": detail or None,
           "boundary_source": source, "download_url": meta.get("gjDownloadURL") or None,
           "licence_id": None,
           "licence_domain": "unclassified", "decision": "quarantined",
           "reason": None}
    if _RESTRICTIVE.search(lic_text) or _RESTRICTIVE.search(detail):
        out["reason"] = "licence restricts commercial use or derivatives: not admitted"
        return out
    m = _match(lic_text)
    if m is None:
        out["reason"] = ("licence not on the allowlist (custom/unknown terms "
                         "are not reproduced by the publisher): needs review")
        return out
    out["licence_id"], out["licence_domain"] = m
    if _OSM_SOURCE.search(_norm(source)):
        out["licence_domain"] = "osm"
        out["reason"] = ("OpenStreetMap-derived source: ODbL lineage stays in "
                         "the osm domain (ADR-0008), not admitted to open")
        return out
    if out["licence_domain"] == "osm":
        out["reason"] = "ODbL licence: osm licence domain (ADR-0008)"
        return out
    if out["licence_domain"] == "sharealike":
        out["reason"] = ("ShareAlike licence: would impose its terms on "
                         "outputs; not admitted to the open product")
        return out
    if _norm(detail) not in _TRIVIAL_DETAIL:
        dm = _match(detail)
        if dm is None or dm[0] != out["licence_id"]:
            out["reason"] = ("licence detail does not reconcile with the "
                             f"declared licence: {detail[:120]!r}")
            return out
    if not meta.get("gjDownloadURL"):
        out["reason"] = "no download URL declared"
        return out
    out["decision"] = "admitted"
    out["reason"] = "recognised open licence; " + METHOD
    return out


UNIT_RE = re.compile(r"^([A-Z]{3})-(ADM[0-5])$")


def normalize_admission_url(url: str) -> str:
    """Canonical form for comparing admitted and requested download URLs."""
    parts = urllib.parse.urlsplit((url or "").strip())
    if not parts.scheme or not parts.hostname:
        raise ValueError(f"bad url: {url!r}")
    scheme = parts.scheme.lower()
    host = parts.hostname.lower()
    port = parts.port
    if port and not ((scheme == "https" and port == 443)
                     or (scheme == "http" and port == 80)):
        netloc = f"{host}:{port}"
    else:
        netloc = host
    path = posixpath.normpath(urllib.parse.unquote(parts.path or "/"))
    if not path.startswith("/"):
        path = "/" + path
    return urllib.parse.urlunsplit((scheme, netloc, path, parts.query, ""))


def admission_url_matches(candidate: str, admitted: str) -> bool:
    """True when `candidate` is the same download URL recorded at admission."""
    if not admitted:
        return False
    try:
        return (normalize_admission_url(candidate)
                == normalize_admission_url(admitted))
    except ValueError:
        return False


def survey(decisions: list[dict]) -> dict:
    by: dict[str, int] = {}
    for d in decisions:
        k = d["decision"] + "/" + d["licence_domain"] + "/" + (d["licence_id"] or "unrecognised")
        by[k] = by.get(k, 0) + 1
    adm = sum(1 for d in decisions if d["decision"] == "admitted")
    return {"units": len(decisions), "admitted": adm,
            "quarantined": len(decisions) - adm, "breakdown": dict(sorted(by.items()))}


def fetch_geoboundaries_index(level: str, *, fetch: Callable[[str], bytes] | None = None
                              ) -> tuple[list[dict], str, str]:
    """Return (metadata records, sha256 of the response body, url).

    `fetch` is injectable (tests are offline). The default goes through the
    SSRF-validated downloader's opener.
    """
    if not re.fullmatch(r"ADM[0-5]", level):
        raise ValueError(f"bad level: {level!r}")
    url = f"{GEOBOUNDARIES_API}/ALL/{level}/"
    if fetch is None:
        def fetch(u: str) -> bytes:  # noqa: E306
            return fetch_bytes(u, max_bytes=GEOBOUNDARIES_INDEX_MAX_BYTES,
                               timeout=60.0)
    body = fetch(url)
    if len(body) > GEOBOUNDARIES_INDEX_MAX_BYTES:
        raise DownloadTooLarge(
            f"response exceeded cap {GEOBOUNDARIES_INDEX_MAX_BYTES}")
    return json.loads(body), hashlib.sha256(body).hexdigest(), url


def _to_utc_dt(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    s = str(value).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def _iso_utc(value: datetime | str | None) -> str | None:
    dt = _to_utc_dt(value)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt is not None else None


def _date_utc(value: datetime | str | None) -> str:
    dt = _to_utc_dt(value)
    if dt is None:
        raise ValueError("evidence observation timestamp is required")
    return dt.strftime("%Y-%m-%d")


def is_admission_stale(adm: dict, *, now: datetime | None = None) -> bool:
    """True when an admission has passed its ``expires_at`` deadline."""
    exp = _to_utc_dt(adm.get("expires_at"))
    if exp is None:
        return False
    ref = _to_utc_dt(now) if now is not None else datetime.now(UTC)
    assert ref is not None
    return ref >= exp


def record_admissions(
    conn,
    dataset_id: str,
    decisions: list[dict],
    *,
    index_url: str,
    index_sha256: str,
    observed_at: datetime | str | None = None,
    expires_at: datetime | str | None = None,
    ttl_days: int | None = DEFAULT_STALENESS_DAYS,
    rule_version: str = RULE_VERSION,
    verification_status: str | None = None,
    allow_independent_verification: bool = False,
    source_snapshot_sha256: str | None = None,
    requires_re_evaluation: bool = False,
) -> int:
    """Persist decisions (append-only history; latest per unit is current).

    Records explicit ``verification_status`` (``rule_admitted`` for rule-based
    matches, never ``verified``), ``rule_version``, and the actual
    ``observed_at`` timestamp of the upstream evidence.

    Trust boundary: ``verification_status`` is restricted to
    ``rule_admitted``/``quarantined`` by default. ``independently_verified``
    is refused unless the caller passes ``allow_independent_verification=True``
    — that flag is the privileged path for a genuinely independent
    verification workflow, not for rule-based surveys. Any other value is
    rejected outright.
    """
    obs_dt = _to_utc_dt(observed_at) or datetime.now(UTC)
    if expires_at is not None:
        exp_dt = _to_utc_dt(expires_at)
    elif ttl_days is not None:
        exp_dt = obs_dt + timedelta(days=int(ttl_days))
    else:
        exp_dt = None
    snap_sha = source_snapshot_sha256 or index_sha256
    n = 0
    for d in decisions:
        vstat = verification_status
        if vstat is None:
            vstat = "rule_admitted" if d["decision"] == "admitted" else "quarantined"
        if vstat not in _ALLOWED_VERIFICATION_STATUS:
            raise ValueError(
                f"verification_status {vstat!r} is not recordable; allowed: "
                f"{sorted(_ALLOWED_VERIFICATION_STATUS)}")
        if vstat == "independently_verified" and not allow_independent_verification:
            raise ValueError(
                "verification_status='independently_verified' requires "
                "allow_independent_verification=True (privileged path for a "
                "genuine independent verification workflow)")
        lic_doc = d.get("licence_doc_url") or LICENCE_DOC_URLS.get(d.get("licence_id") or "")
        conn.execute(
            "INSERT INTO unit_admissions (dataset_id, unit_key, boundary_id,"
            " decision, licence_domain, licence_id, licence_text,"
            " licence_detail, boundary_source, download_url, reason, method,"
            " index_url, index_sha256, verification_status, rule_version,"
            " observed_at, expires_at, licence_doc_url, source_snapshot_sha256,"
            " requires_re_evaluation) VALUES"
            " (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (dataset_id, d["unit_key"], d["boundary_id"], d["decision"],
             d["licence_domain"], d["licence_id"], d["licence_text"],
             d["licence_detail"], d["boundary_source"], d.get("download_url"),
             d["reason"], METHOD, index_url, index_sha256, vstat,
             rule_version, obs_dt, exp_dt, lic_doc, snap_sha,
             bool(requires_re_evaluation)))
        n += 1
    return n


def current_admission(conn, dataset_id: str, unit_key: str) -> dict | None:
    r = conn.execute(
        "SELECT decision, licence_domain, licence_id, licence_text, reason,"
        " boundary_id, download_url, index_url, index_sha256, decided_at,"
        " verification_status, rule_version, observed_at, expires_at,"
        " licence_doc_url, source_snapshot_sha256, requires_re_evaluation"
        " FROM unit_admissions"
        " WHERE dataset_id=%s AND unit_key=%s ORDER BY decided_at DESC,"
        " admission_id DESC LIMIT 1", (dataset_id, unit_key)).fetchone()
    if r is None:
        return None
    return dict(zip(("decision", "licence_domain", "licence_id", "licence_text",
                     "reason", "boundary_id", "download_url", "index_url",
                     "index_sha256", "decided_at", "verification_status",
                     "rule_version", "observed_at", "expires_at",
                     "licence_doc_url", "source_snapshot_sha256",
                     "requires_re_evaluation"), r, strict=False))


def admitted_unit_card(
    conn,
    base_card: dict,
    unit_key: str,
    download_url: str,
    *,
    now: datetime | None = None,
) -> dict:
    """A dataset card scoped to ONE admitted unit, for the acquisition gate.

    Raises PermissionError unless the latest recorded decision for the unit is
    ``admitted``, not flagged for re-evaluation, and not stale/expired.
    Rule-based admissions are labeled ``rule_admitted`` (never ``verified``)
    and dated at evidence observation time (never at card-materialization time).
    """
    adm = current_admission(conn, base_card["dataset_id"], unit_key)
    if adm is None:
        raise PermissionError(f"{unit_key}: no admission decision recorded")
    if adm["decision"] != "admitted":
        raise PermissionError(f"{unit_key}: {adm['decision']} — {adm['reason']}")
    if adm.get("requires_re_evaluation"):
        raise PermissionError(f"{unit_key}: admission flagged for re-evaluation")
    if is_admission_stale(adm, now=now):
        raise PermissionError(
            f"{unit_key}: admission evidence expired at {_iso_utc(adm.get('expires_at'))}")
    if not admission_url_matches(download_url, adm.get("download_url") or ""):
        raise PermissionError(
            f"{unit_key}: download URL does not match the URL recorded at admission")

    vstat_raw = adm.get("verification_status") or "rule_admitted"
    if vstat_raw == "independently_verified":
        card_ver_status = "verified"
        card_eval_status = "verified"
    elif vstat_raw == "rule_admitted":
        card_ver_status = "rule_admitted"
        card_eval_status = "rule_admitted"
    else:
        raise PermissionError(
            f"{unit_key}: verification_status={vstat_raw!r} is not eligible for acquisition")

    obs_ts = adm.get("observed_at") or adm.get("decided_at")
    obs_date = _date_utc(obs_ts)
    obs_iso = _iso_utc(obs_ts)
    dec_iso = _iso_utc(adm.get("decided_at"))
    exp_iso = _iso_utc(adm.get("expires_at"))
    rule_ver = adm.get("rule_version") or RULE_VERSION
    lic_url = adm.get("licence_doc_url") or LICENCE_DOC_URLS.get(adm.get("licence_id") or "") or adm["index_url"]
    snap_sha = adm.get("source_snapshot_sha256") or adm["index_sha256"]

    card = json.loads(json.dumps(base_card))
    verification_block = {
        "status": card_ver_status,
        "method": METHOD,
        "evaluated_at": obs_date,
        "reviewed_by": "meridian-admission-rules",
        "rule_version": rule_ver,
        "observed_at": obs_iso,
        "decided_at": dec_iso,
    }
    if exp_iso is not None:
        verification_block["expires_at"] = exp_iso

    card["licence"] = {
        "name": adm["licence_text"], "spdx_id": adm["licence_id"],
        "scope": "asset", "licence_url": lic_url,
        "attribution": f"{base_card.get('title', base_card['dataset_id'])}: "
                       f"{unit_key} ({adm['licence_text']})",
        "restrictions": ["Attribution to the unit's national source required; "
                         "licence declared by the publisher per unit (rule-based; "
                         "not independent legal verification)"],
        "verification": verification_block,
    }
    card["licence_domain"] = adm["licence_domain"]
    card["evaluation_status"] = card_eval_status
    card["admission_status"] = "accepted_with_restrictions"
    card["evidence"] = list(base_card.get("evidence") or []) + [{
        "url": adm["index_url"],
        "supports": ["licence"],
        "result": "ok",
        "checked_at": obs_date,
        "observed_at": obs_iso,
        "sha256": snap_sha,
        "notes": f"{rule_ver}; decision={adm['decision']}; rationale={adm['reason']}",
    }]
    card["access"] = dict(card.get("access") or {},
                          download_urls=[{"url": download_url, "format": "GeoJSON",
                                          "access": "direct"}],
                          access_mechanism="direct_download", auth_required="none",
                          availability="available")
    return card
