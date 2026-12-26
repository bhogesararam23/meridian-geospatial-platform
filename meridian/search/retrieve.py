"""Candidate retrieval for the gazetteer (GEO-0007 / M5, Workstream G).

Indexed candidate generation — never a full gazetteer scan. Each path
returns doc_ids with match evidence; the ranker combines them.

Paths:
  exact    — normalized name equality (norm / fold / roman)
  prefix   — search_name_prefixes bounded prefix index
  tokens   — tsvector 'simple' match (all query terms present)
  fuzzy    — pg_trgm similarity on norm/fold/roman (bounded)
  extid    — confirmed external identifier lookup -> entity -> doc
"""
from __future__ import annotations

from . import normalize as nz
from .context import (
    filter_candidates_by_context,
    resolve_admin_context,
    split_place_context,
)

MAX_CANDIDATES = 1000


def escape_like(s: str) -> str:
    """Escape LIKE wildcards in user text (default escape char is \\)."""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def name_matches_query_prefix(norm: str, q: str) -> bool:
    """True when q is a prefix of the full name or of a later token.

    Same rule autocomplete already applies after the 3-char index key.
    """
    if not norm or not q:
        return False
    if norm.startswith(q):
        return True
    return f" {q}" in f" {norm}"


# The prefix path used to return EVERY name sharing the query's first 3
# characters (thousands in a populous region), all of which were then
# loaded and ranked in Python. Bounded by prominence (GEO-0011 M9 load
# benchmark: dominant per-request cost).
PREFIX_CANDIDATE_LIMIT = 300


class AmbiguousGeneration(ValueError):
    """Several generations are active and the caller named none."""


def _as_boxes(bbox) -> list[tuple]:
    """Normalize a single box or list of boxes for SQL filters."""
    if not bbox:
        return []
    if isinstance(bbox, list):
        return list(bbox)
    return [bbox]


def _gen(conn, generation_id: str | None):
    """Resolve the generation to query. With several ACTIVE (regional)
    generations an unqualified call is ambiguous: picking one silently
    would answer from a single region, so it raises. SearchService always
    passes an explicit generation (federating when there are several)."""
    if generation_id:
        return generation_id
    rows = conn.execute(
        "SELECT generation_id FROM search_index_generations"
        " WHERE status='active' ORDER BY scope").fetchall()
    if len(rows) > 1:
        raise AmbiguousGeneration(
            f"{len(rows)} active search generations; pass generation_id "
            "or use SearchService (federated)")
    return str(rows[0][0]) if rows else None


def _docs_for_names(conn, generation_id: str, name_ids: list[str]):
    """name_ids -> {doc_id: set(name_ids)} preserving evidence."""
    out: dict[str, set] = {}
    for i in range(0, len(name_ids), 500):
        chunk = name_ids[i:i + 500]
        for r in conn.execute(
                "SELECT doc_id, name_id FROM search_names"
                " WHERE generation_id=%s AND name_id = ANY(%s::uuid[])",
                (generation_id, chunk)).fetchall():
            out.setdefault(str(r[0]), set()).add(str(r[1]))
    return out


def retrieve(conn, query: str, *, generation_id: str | None = None,
             country: str | None = None, feature_types: list[str] | None = None,
             bbox: tuple | list[tuple] | None = None,
             limit: int = MAX_CANDIDATES,
             fuzzy: bool = True) -> dict:
    """Return {doc_id: {name_ids, paths}} candidate map.

    paths values: subset of {'exact','prefix','tokens','fuzzy','extid'}."""
    gid = _gen(conn, generation_id)
    if gid is None:
        return {"generation_id": None, "candidates": {}}
    place_query, context = split_place_context(query)
    lookup = place_query if context else query
    q = nz.normalize_text(lookup)
    if not q:
        return {"generation_id": gid, "candidates": {}}
    qfold = nz.fold_text(lookup)
    qroman = nz.romanize(lookup)
    qtoks = q.split()

    cand: dict[str, dict] = {}

    def add(doc_id: str, path: str, name_id: str | None = None):
        c = cand.setdefault(doc_id, {"name_ids": set(), "paths": set()})
        c["paths"].add(path)
        if name_id:
            c["name_ids"].add(name_id)

    # ---- exact normalized match ----
    rows = conn.execute(
        "SELECT name_id, doc_id, kind FROM search_names"
        " WHERE generation_id=%s AND (norm=%s OR fold=%s"
        "  OR (%s::text IS NOT NULL AND roman=%s))",
        (gid, q, qfold, qroman, qroman)).fetchall()
    for nid, did, _kind in rows:
        add(str(did), "exact", str(nid))

    # ---- prefix (bounded index) ----
    pre = q[:3] if len(q) >= 3 else (q[:2] if len(q) == 2 else None)
    if pre and len(q) >= 2:
        # the request filters belong BEFORE the prominence cut: applied
        # afterwards, the 300 most populous names of the 3-char key could
        # all be excluded and a filtered query would find no prefix match
        extra, params = "", [gid, pre]
        if country:
            extra += " AND upper(d.country_code)=%s"
            params.append(country.upper()[:3])
        if feature_types:
            extra += " AND d.feature_type = ANY(%s)"
            params.append(feature_types)
        boxes = _as_boxes(bbox)
        if boxes:
            parts = []
            for b in boxes:
                parts.append("(d.minx <= %s AND d.maxx >= %s"
                             " AND d.miny <= %s AND d.maxy >= %s)")
                params += [b[2], b[0], b[3], b[1]]
            extra += " AND (" + " OR ".join(parts) + ")"
        # Multi-token queries must not stop at the 3-char key. "den haag"
        # otherwise retrieves every name whose token starts with "den".
        # Apply the full-query prefix before the prominence LIMIT.
        if len(qtoks) >= 2:
            like = escape_like(q)
            extra += " AND (n.norm LIKE %s OR n.norm LIKE %s)"
            params += [like + "%", "% " + like + "%"]
        params.append(PREFIX_CANDIDATE_LIMIT)
        rows = conn.execute(
            "SELECT n.name_id, n.doc_id FROM"  # nosec B608 — dynamic clauses are internal literals; values bound via %s
            " search_name_prefixes p JOIN search_names n"
            "  ON n.name_id=p.name_id AND n.generation_id=p.generation_id"
            " JOIN search_documents d ON d.doc_id=n.doc_id"
            " WHERE p.generation_id=%s AND p.prefix=%s" + extra +
            " ORDER BY d.population DESC NULLS LAST, n.norm"
            " LIMIT %s", params).fetchall()
        for nid, did in rows:
            add(str(did), "prefix", str(nid))

    # ---- token/tsvector match (all query terms must appear) ----
    if len(qtoks) >= 1:
        tsq = " & ".join(f"'{t}'" for t in qtoks)
        try:
            rows = conn.execute(
                "SELECT name_id, doc_id FROM search_names"
                " WHERE generation_id=%s AND tsv @@ to_tsquery('simple',%s)",
                (gid, tsq)).fetchall()
        except Exception:
            rows = []
        for nid, did in rows:
            add(str(did), "tokens", str(nid))

    # ---- fuzzy trigram (bounded by pg_trgm index + LIMIT) ----
    # Typo tolerance only matters when nothing matched the query exactly:
    # an exact name match outranks any fuzzy neighbour by construction
    # (exact 50-100 vs fuzzy <= 20, fuzzy-only capped at 45), so running
    # the most expensive query (62 of 114 ms per federated search on the
    # M9 pilot) when exact candidates exist only appends a low-confidence
    # tail. Skipped per generation; measured on the golden set.
    has_exact = any("exact" in c["paths"] for c in cand.values())
    if fuzzy and len(q) >= 3 and not has_exact:
        rows = conn.execute(
            "SELECT name_id, doc_id FROM ("
            " SELECT name_id, doc_id,"
            "  greatest(similarity(norm,%s), similarity(fold,%s)) AS sim"
            " FROM search_names"
            " WHERE generation_id=%s AND (norm %% %s OR fold %% %s)"
            " ) t ORDER BY sim DESC LIMIT 200",
            (q, qfold, gid, q, qfold)).fetchall()
        for nid, did, *_ in rows:
            add(str(did), "fuzzy", str(nid))

    # ---- external identifier: "namespace:id" or bare known ids ----
    if ":" in query.strip():
        ns, _, xid = query.strip().partition(":")
        rows = conn.execute(
            "SELECT DISTINCT d.doc_id FROM search_documents d"
            " JOIN external_identifier_mappings m"
            "  ON m.entity_id = d.entity_id"
            " WHERE d.generation_id=%s AND m.namespace=%s"
            "  AND m.external_id=%s AND m.status='confirmed'",
            (gid, ns, xid)).fetchall()
        for (did,) in rows:
            add(str(did), "extid")

    # ---- filters + fetch doc context for survivors ----
    doc_ids = list(cand.keys())
    if not doc_ids:
        return {"generation_id": gid, "candidates": {}}
    docs = {}
    for i in range(0, len(doc_ids), 500):
        chunk = doc_ids[i:i + 500]
        sql = ("SELECT doc_id, entity_id, public_id, entity_class,"
               " feature_type, display_name, country_code, admin1_code,"
               " admin2_code, admin1_name, admin2_name, locality_name,"
               " neighbourhood, postal_code, street_name, house_number,"
               " category, categories, population, importance,"
               " licence_domains, attribution,"
               " ST_X(point) AS plon, ST_Y(point) AS plat,"
               " minx, miny, maxx, maxy"
               " FROM search_documents WHERE generation_id=%s"
               " AND doc_id = ANY(%s::uuid[])")
        doc_params: list = [gid, chunk]
        if country:
            sql += " AND upper(country_code)=%s"
            doc_params.append(country.upper()[:3])
        if feature_types:
            sql += " AND feature_type = ANY(%s)"
            doc_params.append(feature_types)
        boxes = _as_boxes(bbox)
        if boxes:
            parts = []
            for b in boxes:
                parts.append("(minx <= %s AND maxx >= %s AND miny <= %s"
                             " AND maxy >= %s)")
                doc_params += [b[2], b[0], b[3], b[1]]
            sql += " AND (" + " OR ".join(parts) + ")"
        for r in conn.execute(sql, doc_params).fetchall():
            docs[str(r[0])] = {
                "doc_id": str(r[0]), "entity_id": str(r[1]),
                "public_id": r[2], "entity_class": r[3],
                "feature_type": r[4], "display_name": r[5],
                "country_code": r[6], "admin1_code": r[7],
                "admin2_code": r[8], "admin1_name": r[9],
                "admin2_name": r[10], "locality_name": r[11],
                "neighbourhood": r[12], "postal_code": r[13],
                "street_name": r[14], "house_number": r[15],
                "category": r[16], "categories": list(r[17] or []),
                "population": r[18], "importance": r[19],
                "licence_domains": list(r[20] or []),
                "attribution": r[21],
                "point": (r[22], r[23]) if r[22] is not None else None,
                "bbox": (r[24], r[25], r[26], r[27])}

    # attach matched name details for the ranker
    all_nids = sorted({n for c in cand.values() for n in c["name_ids"]})
    name_info: dict[str, dict] = {}
    for i in range(0, len(all_nids), 500):
        for r in conn.execute(
                "SELECT name_id, doc_id, kind, name, norm, fold, roman,"
                " lang, script, is_preferred, is_short, is_colloquial"
                " FROM search_names WHERE generation_id=%s"
                " AND name_id = ANY(%s::uuid[])",
                (gid, all_nids[i:i + 500])).fetchall():
            name_info[str(r[0])] = {
                "name_id": str(r[0]), "doc_id": str(r[1]), "kind": r[2],
                "name": r[3], "norm": r[4], "fold": r[5], "roman": r[6],
                "lang": r[7], "script": r[8], "preferred": r[9],
                "short": r[10], "colloquial": r[11]}

    out = {}
    for did, c in cand.items():
        if did not in docs:
            continue
        matched = [name_info[n] for n in c["name_ids"]
                   if n in name_info]
        out[did] = {"doc": docs[did], "paths": sorted(c["paths"]),
                    "names": matched}
    if context:
        resolved = resolve_admin_context(conn, gid, context)
        out = filter_candidates_by_context(out, context, resolved)
    # deterministic order before ranking
    return {"generation_id": gid, "candidates": out}
