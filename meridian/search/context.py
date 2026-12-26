"""Comma-separated place/admin context for gazetteer queries (GEO-0015).

A query such as ``Bergen, Noord-Holland`` names a place and an
administrative constraint. Retrieval and ranking use the left-hand
place text. The right-hand context must match stored admin fields or
an administrative entity already in the same search generation.

Cross-source admin codes are not assumed equal. When one source labels
the province ``North Holland`` (code 07) and another ``Noord-Holland``
(code 27), a shared municipality ``admin2_code`` already present on
indexed documents is enough to keep both. Missing context matches fail
closed: the query returns no hits rather than ignoring the qualifier.
"""
from __future__ import annotations

from . import normalize as nz

ADMIN_CONTEXT_CLASSES = ("first_order_admin", "boundary", "country")


def split_place_context(query: str | None) -> tuple[str, str | None]:
    """Split ``place, context`` on the first comma.

    Returns ``(query, None)`` when either side is empty so a trailing
    comma does not change retrieval.
    """
    raw = "" if query is None else str(query)
    if "," not in raw:
        return raw, None
    left, right = raw.split(",", 1)
    left, right = left.strip(), right.strip()
    if not left or not right:
        return raw, None
    return left, right


def admin_fields_match_context(doc: dict, context: str | None) -> bool:
    """True when stored admin or country fields equal the folded context."""
    ctx = nz.fold_text(context)
    if not ctx or not doc:
        return False
    for field in ("admin1_name", "admin2_name", "locality_name"):
        val = nz.fold_text(doc.get(field))
        if val and val == ctx:
            return True
    cc = str(doc.get("country_code") or "").strip()
    if cc and ctx in {cc.casefold(), cc[:2].casefold()}:
        return True
    return False


def empty_resolution() -> dict:
    return {
        "admin1_codes": set(),
        "admin2_codes": set(),
        "country_codes": set(),
    }


def resolve_admin_context(conn, generation_id: str, context: str) -> dict:
    """Resolve context text against admin/country names in one generation."""
    resolved = empty_resolution()
    q = nz.normalize_text(context)
    qfold = nz.fold_text(context)
    if not q:
        return resolved
    rows = conn.execute(
        "SELECT DISTINCT d.entity_class, d.admin1_code, d.admin2_code,"
        " d.country_code"
        " FROM search_names n"
        " JOIN search_documents d"
        "  ON d.doc_id=n.doc_id AND d.generation_id=n.generation_id"
        " WHERE n.generation_id=%s AND (n.norm=%s OR n.fold=%s)"
        " AND d.entity_class = ANY(%s)",
        (generation_id, q, qfold, list(ADMIN_CONTEXT_CLASSES)),
    ).fetchall()
    for entity_class, admin1, admin2, country in rows:
        if entity_class == "country" and country:
            resolved["country_codes"].add(str(country))
            continue
        if admin1:
            resolved["admin1_codes"].add(str(admin1))
        if entity_class == "boundary" and admin2:
            resolved["admin2_codes"].add(str(admin2))
    # Locality aliases such as "Den Haag" are stored on place documents,
    # not on first_order_admin rows. Collect those municipality codes
    # without treating the locality as a whole province.
    place_rows = conn.execute(
        "SELECT DISTINCT d.admin2_code"
        " FROM search_names n"
        " JOIN search_documents d"
        "  ON d.doc_id=n.doc_id AND d.generation_id=n.generation_id"
        " WHERE n.generation_id=%s AND (n.norm=%s OR n.fold=%s)"
        " AND d.entity_class = 'place'"
        " AND d.admin2_code IS NOT NULL",
        (generation_id, q, qfold),
    ).fetchall()
    for (admin2,) in place_rows:
        if admin2:
            resolved["admin2_codes"].add(str(admin2))
    if resolved["admin1_codes"]:
        extra = conn.execute(
            "SELECT DISTINCT admin2_code FROM search_documents"
            " WHERE generation_id=%s AND admin1_code = ANY(%s)"
            " AND admin2_code IS NOT NULL",
            (generation_id, list(resolved["admin1_codes"])),
        ).fetchall()
        for (admin2,) in extra:
            if admin2:
                resolved["admin2_codes"].add(str(admin2))
    return resolved


def doc_matches_resolved_context(doc: dict, context: str | None,
                                 resolved: dict | None) -> bool:
    """Match a document to context using fields, then resolved codes."""
    if admin_fields_match_context(doc, context):
        return True
    if not resolved:
        return False
    admin1 = doc.get("admin1_code")
    if admin1 and str(admin1) in resolved.get("admin1_codes", set()):
        return True
    admin2 = doc.get("admin2_code")
    if admin2 and str(admin2) in resolved.get("admin2_codes", set()):
        return True
    country_codes = resolved.get("country_codes") or set()
    admin_resolved = bool(
        resolved.get("admin1_codes") or resolved.get("admin2_codes"))
    cc = doc.get("country_code")
    if (country_codes and not admin_resolved and cc
            and str(cc) in country_codes):
        return True
    return False


def filter_candidates_by_context(candidates: dict, context: str | None,
                                 resolved: dict | None = None) -> dict:
    """Keep name hits that satisfy context, then same-municipality peers.

    Peer expansion uses ``admin2_code`` values already present on matched
    candidates. It does not invent province aliases.
    """
    if not context:
        return candidates
    matched: dict[str, dict] = {}
    pending: dict[str, dict] = {}
    admin2_from_matches: set[str] = set()
    for did, cand in candidates.items():
        doc = cand.get("doc") or {}
        if doc_matches_resolved_context(doc, context, resolved):
            kept = dict(cand)
            kept["context_match"] = True
            matched[did] = kept
            if doc.get("admin2_code"):
                admin2_from_matches.add(str(doc["admin2_code"]))
        else:
            pending[did] = cand
    if admin2_from_matches:
        for did, cand in pending.items():
            admin2 = (cand.get("doc") or {}).get("admin2_code")
            if admin2 and str(admin2) in admin2_from_matches:
                kept = dict(cand)
                kept["context_match"] = True
                matched[did] = kept
    return matched
