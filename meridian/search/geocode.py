"""Forward, structured and reverse geocoding (GEO-0007 / M5,
Workstreams F, H, I).

Honesty rules enforced here:
- precision is classified from the matched feature type and the
  available evidence — a city-centroid match is 'locality', never
  'address'
- reverse geocoding returns containment context + nearest features
  with distances; it never invents a street address
- distances use great-circle (haversine) or PostGIS geography — never
  Web-Mercator planar
"""
from __future__ import annotations


from . import normalize as nz
from . import retrieve, rank

GEOCODE_VERSION = "1.0"

# reverse-geocode distance tiers (meters, great-circle)
TIER_POI = 2_000
TIER_NEIGHBOURHOOD = 10_000
TIER_LOCALITY = 50_000
TIER_REGION = 250_000
MAX_NEAREST = 100_000  # metres — ST_DWithin on geography is in metres


def _shape_result(scored: dict | None, rank_result: dict) -> dict:
    doc = rank_result["doc"]
    coord = None
    if doc.get("point"):
        coord = {"lon": doc["point"][0], "lat": doc["point"][1]}
    return {
        "entity_id": doc["entity_id"],
        "public_id": doc["public_id"],
        "name": doc["display_name"],
        "matched_name": rank_result.get("matched_name"),
        "feature_type": doc["feature_type"],
        "entity_class": doc.get("entity_class"),
        "admin1": doc.get("admin1_name"),
        "admin2": doc.get("admin2_name"),
        "precision": rank_result["precision"],
        "confidence": rank_result["confidence"],
        "coordinate": coord,
        "bbox": ({"min_lon": doc["bbox"][0], "min_lat": doc["bbox"][1],
                  "max_lon": doc["bbox"][2], "max_lat": doc["bbox"][3]}
                 if doc.get("bbox") and all(
                     v is not None for v in doc["bbox"]) else None),
        "address": _format_address(doc),
        "hierarchy": _hierarchy(doc),
        "category": doc.get("category"),
        "categories": doc.get("categories") or [],
        "population": doc.get("population"),
        "country_code": doc.get("country_code"),
        "attribution": doc.get("attribution") or {},
        "licence_domains": doc.get("licence_domains") or [],
        "score": rank_result["score"],
    }


def _hierarchy(doc: dict) -> dict:
    h = {}
    for k in ("country_code", "admin1_code", "admin2_code",
              "locality_name", "neighbourhood", "postal_code",
              "street_name", "house_number"):
        if doc.get(k):
            h[k] = doc[k]
    for k in ("admin1_name", "admin2_name"):
        if doc.get(k):
            h[k] = doc[k]
    return h


def _format_address(doc: dict) -> str | None:
    """Deterministic address line from available components — parts are
    joined only when present; nothing is interpolated."""
    parts = []
    if doc.get("house_number") and doc.get("street_name"):
        parts.append(f"{doc['house_number']} {doc['street_name']}")
    elif doc.get("street_name"):
        parts.append(doc["street_name"])
    for k in ("locality_name", "neighbourhood", "admin2_name",
              "admin1_name", "postal_code"):
        if doc.get(k):
            parts.append(str(doc[k]))
    return ", ".join(parts) if parts else None


# ------------------------------------------------------------- forward

def forward_geocode(conn, query: str, *, generation_id=None, lang=None,
                    country=None, feature_types=None, category=None,
                    proximity=None, viewbox=None, limit=10,
                    include_explain=False) -> dict:
    """Free-text forward geocoding."""
    gid = retrieve._gen(conn, generation_id)
    if gid is None:
        return {"generation_id": None, "query": query, "results": [],
                "warnings": ["no active search index"]}
    types = list(feature_types or [])
    if category and "poi" not in types:
        types.append("poi")
    res = retrieve.retrieve(
        conn, query, generation_id=gid, country=country,
        feature_types=types or None, bbox=viewbox, limit=400)
    scored = rank.rank_candidates(
        res["candidates"], query, lang=lang, country=country,
        proximity=proximity, viewbox=viewbox, limit=limit)
    results = [_shape_result(res, s) for s in scored]
    # category post-filter (categories are doc attributes, cheap here)
    if category:
        cat = category.lower()
        results = [r for r in results
                   if cat in [str(c).lower() for c in
                              (r.get("categories") or [])] or
                   (r.get("category") and
                    cat in str(r["category"]).lower())]
    warnings = []
    if not results:
        warnings.append("no candidates matched")
    elif results[0]["confidence"] == "low":
        warnings.append("top match is low-confidence")
    return {
        "generation_id": gid, "query": query,
        "results": results,
        "warnings": warnings,
    }


# ---------------------------------------------------------- structured

def structured_geocode(conn, fields: dict, *, generation_id=None,
                       limit=10) -> dict:
    """Structured address/place query. Fields act as constraints +
    evidence, not blind concatenation.

    Recognized fields: country, admin1, admin2, locality, neighbourhood,
    street, house_number, postal_code, q (free text), category.
    """
    gid = retrieve._gen(conn, generation_id)
    if gid is None:
        return {"generation_id": None, "results": [],
                "warnings": ["no active search index"]}
    # build a constrained candidate pool: start from text if given else
    # all docs in scope filtered by structured columns
    text = (fields.get("q") or "").strip()
    # gazetteer-style query: {"locality": "kathmandu"} means "the place
    # named kathmandu", not "features inside a locality named …" —
    # promote it to the retrieval text and drop it from column filters.
    locality_as_query = False
    if not text and fields.get("locality"):
        text = str(fields["locality"]).strip()
        locality_as_query = True
    country = _resolve_country(conn, gid, fields.get("country"))
    warnings = []
    fields = dict(fields)
    if fields.get("country"):
        if country is None:
            warnings.append(
                f"country {fields['country']!r} did not resolve to a "
                "known country code — treated as unconstrained")
            fields.pop("country")
        else:
            fields["country"] = country
    conflicts: list = []

    # detect conflicting components: e.g. locality AND street where the
    # street's locality differs — we can't verify without candidates;
    # surface ambiguity instead of silently merging
    if fields.get("street") and fields.get("locality"):
        pass  # resolved during scoring below

    if text:
        res = retrieve.retrieve(
            conn, text, generation_id=gid, country=country,
            limit=400)
        scored = rank.rank_candidates(
            res["candidates"], text, country=country, limit=limit * 4)
    else:
        # no free text: query docs directly by structured columns
        scored = _structured_scan(conn, gid, fields, limit * 4)

    # apply structured constraints as filters/evidence
    kept = []
    for s in scored:
        doc = s["doc"]
        ok = True
        for f, col in (("admin1", "admin1_code"), ("admin2", "admin2_code"),
                       ("locality", "locality_name"),
                       ("neighbourhood", "neighbourhood"),
                       ("postal_code", "postal_code"),
                       ("street", "street_name"),
                       ("house_number", "house_number")):
            if f == "locality" and locality_as_query:
                continue  # already used as the retrieval query
            want = fields.get(f)
            if not want:
                continue
            have = doc.get(col)
            if have is None or nz.normalize_text(str(have)) != \
                    nz.normalize_text(str(want)):
                # locality/street may legitimately differ in case or
                # abbreviation — normalized equality required, else drop
                ok = False
                break
        if ok:
            kept.append(s)
    if text and not kept and scored:
        warnings.append(
            "no result satisfied all structured constraints — "
            "returning unconstrained matches for review")
        kept = scored[:limit]
    results = [_shape_result(None, s) for s in kept[:limit]]
    return {"generation_id": gid, "fields": fields,
            "results": results, "warnings": warnings,
            "conflicts": conflicts}


def _resolve_country(conn, gid: str, value) -> str | None:
    """Structured 'country' field -> ISO-ish code. Accepts a 3-letter
    code directly; otherwise resolves a country *name* against the
    index's country docs (never guesses — unknown stays None)."""
    if not value:
        return None
    v = str(value).strip()
    # stored country_code is ISO-3166-1 alpha-2
    if len(v) == 2 and v.isalpha():
        return v.upper()
    if len(v) == 3 and v.isalpha():
        # alpha-3 input: resolve via country-name index below; never
        # pass an unresolvable alpha-3 through as if it were alpha-2
        pass
    norm = nz.normalize_text(v)
    if not norm:
        return None
    row = conn.execute(
        "SELECT d.country_code FROM search_documents d"
        " JOIN search_names n ON n.doc_id=d.doc_id"
        "  AND n.generation_id=d.generation_id"
        " WHERE d.generation_id=%s AND d.feature_type='country'"
        "  AND n.norm=%s LIMIT 1", (gid, norm)).fetchone()
    return row[0] if row else None


def _structured_scan(conn, gid: str, fields: dict, limit: int):
    """Docs matching structured columns when no free text is given.
    Scored by column-equality evidence only."""
    where = ["generation_id=%s"]
    params: list = [gid]
    for f, col in (("country", "country_code"), ("admin1", "admin1_code"),
                   ("admin2", "admin2_code"), ("postal_code",
                                               "postal_code"),
                   ("house_number", "house_number")):
        v = fields.get(f)
        if v:
            where.append(f"{col} = %s")
            params.append(str(v).upper()[:3] if f == "country"
                          else str(v))
    for f, col in (("locality", "locality_name"),
                   ("neighbourhood", "neighbourhood"),
                   ("street", "street_name")):
        v = fields.get(f)
        if v:
            where.append(f"lower({col}) = lower(%s)")
            params.append(str(v))
    sql = ("SELECT doc_id, entity_id, public_id, entity_class,"  # nosec B608  # noqa: S608 — where/cfilter clauses are literals; values bound via %s
           " feature_type, display_name, country_code, admin1_code,"
           " admin2_code, admin1_name, admin2_name, locality_name,"
           " neighbourhood, postal_code, street_name, house_number,"
           " category, categories, population, importance,"
           " licence_domains, attribution, ST_X(point) plon,"
           " ST_Y(point) plat, minx, miny, maxx, maxy"
           " FROM search_documents WHERE " + " AND ".join(where) +
           " LIMIT %s")
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        doc = {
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
        out.append({"doc_id": str(r[0]), "doc": doc, "paths": ["structured"],
                    "names": [], "score": 100.0,
                    "signals": {"structured_match": 100.0},
                    "matched_name": None,
                    "confidence": "high",
                    "precision": rank.precision_for(doc["feature_type"])})
    return out


# ------------------------------------------------------------ reverse

def reverse_geocode(conn, lat: float, lon: float, *,
                    generation_id=None, limit=5) -> dict:
    """Coordinate -> geographic context. Returns containment hierarchy +
    nearest features with distances and an honest precision class."""
    gid = retrieve._gen(conn, generation_id)
    if gid is None:
        return {"generation_id": None, "results": [],
                "warnings": ["no active search index"]}
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("lat/lon out of range")

    # 1) containing polygons: country/region docs whose geom covers pt
    containers = conn.execute(
        "SELECT doc_id, entity_id, public_id, entity_class, feature_type,"
        " display_name, country_code, admin1_code, admin2_code,"
        " admin1_name, admin2_name, locality_name, neighbourhood,"
        " postal_code, street_name, house_number, category, categories,"
        " population, importance, licence_domains, attribution,"
        " ST_X(ST_Centroid(geom)) clon, ST_Y(ST_Centroid(geom)) clat"
        " FROM search_documents"
        " WHERE generation_id=%s AND geom IS NOT NULL"
        "  AND ST_Contains(geom, ST_SetSRID(ST_MakePoint(%s,%s),4326))"
        " ORDER BY feature_type='country' DESC,"
        "         ST_Area(geom) ASC LIMIT 10",
        (gid, lon, lat)).fetchall()

    # 2) nearest point features in expanding tiers
    boxes = _nearby_boxes(lon, lat, MAX_NEAREST)
    nearest = conn.execute(
        "SELECT doc_id, entity_id, public_id, entity_class, feature_type,"  # nosec B608  # noqa: S608 — clauses are literals; values bound via %s
        " display_name, country_code, admin1_code, admin2_code,"
        " admin1_name, admin2_name, locality_name, neighbourhood,"
        " postal_code, street_name, house_number, category, categories,"
        " population, importance, licence_domains, attribution,"
        " ST_X(point) plon, ST_Y(point) plat,"
        " ST_DistanceSphere(point::geometry,"
        "  ST_SetSRID(ST_MakePoint(%s,%s),4326)) AS dist_m"
        " FROM search_documents"
        " WHERE generation_id=%s AND point IS NOT NULL"
        "  AND (" + " OR ".join(
            ["point && ST_MakeEnvelope(%s,%s,%s,%s,4326)"] * len(boxes)) + ")"
        "  AND ST_DWithin(point::geography,"
        "   ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography, %s)"
        " ORDER BY dist_m LIMIT %s",
        (lon, lat, gid, *[v for b in boxes for v in b],
         lon, lat, MAX_NEAREST, limit * 4)).fetchall()

    def _doc(r, dist=None, contained=False):
        return {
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
            "bbox": None,
            "_dist_m": dist if dist is not None else
                      (float(r[24]) if len(r) > 24 and r[24] is not None
                       else None),
            "_contained": contained}

    results = []
    seen = set()
    # containers first (strongest context)
    for r in containers:
        d = _doc(r, contained=True)
        d["precision"] = ("country" if d["feature_type"] == "country"
                          else "admin_area")
        d["confidence"] = "high"
        results.append(d)
        seen.add(d["entity_id"])
    # nearest points
    for r in nearest:
        d = _doc(r)
        if d["entity_id"] in seen:
            continue
        seen.add(d["entity_id"])
        # precision from distance + feature type
        dist = d["_dist_m"] or 0
        ft = d["feature_type"]
        if ft == "poi" and dist <= TIER_POI:
            prec = "poi"
        elif ft == "neighbourhood" and dist <= TIER_NEIGHBOURHOOD:
            prec = "neighbourhood"
        elif ft in ("locality", "place") and dist <= TIER_LOCALITY:
            prec = "locality"
        elif ft == "region" and dist <= TIER_REGION:
            prec = "admin_area"
        else:
            prec = "place"
        d["precision"] = prec
        d["confidence"] = ("high" if dist <= TIER_LOCALITY else
                           "medium" if dist <= TIER_REGION else "low")
        results.append(d)
        if len(results) >= limit + len(containers):
            break

    warnings = []
    if not results:
        warnings.append("no geographic context found — coordinate only")
    elif not any(r.get("_contained") for r in results):
        warnings.append("coordinate outside known boundaries; "
                        "nearest features only")
    # never claim address precision without street/house evidence
    for r in results:
        if r["precision"] in ("address", "street") and \
                not (r.get("street_name") or r.get("house_number")):
            r["precision"] = "place"
            r["confidence"] = "low"
    # shape for API
    out = []
    for r in results[:limit + 5]:
        s = _shape_result(None, {"doc": r, "score": 0,
                                 "signals": {}, "matched_name": None,
                                 "confidence": r["confidence"],
                                 "precision": r["precision"]})
        if r.get("_dist_m") is not None:
            s["distance_m"] = round(r["_dist_m"], 1)
        s["contained"] = bool(r.get("_contained"))
        out.append(s)
    return {"generation_id": gid, "lat": lat, "lon": lon,
            "results": out, "warnings": warnings}


# ---------------------------------------------------------- autocomplete

def _nearby_boxes(lon: float, lat: float, meters: float) -> list[tuple]:
    """Conservative lon/lat envelopes (1–2, split at the antimeridian)
    that contain every point within `meters` of (lon, lat). Used as an
    index-friendly prefilter (`point && envelope` hits the GiST index on
    the geometry column) in front of the exact ST_DWithin on geography,
    which cannot use that index and previously scanned the whole
    generation. Built from spherical cardinal destinations
    (``bboxutil.radius_bbox``) with a 5% margin; the exact test still
    decides membership."""
    from .bboxutil import radius_bbox, split_lonlat_bbox

    if meters <= 0:
        return [(lon, lat, lon, lat)]
    padded = meters * 1.05
    mnx, mny, mxx, mxy = radius_bbox(lon, lat, padded)
    return split_lonlat_bbox(mnx, mny, mxx, mxy)


AUTOCOMPLETE_CANDIDATE_LIMIT = 400


def _escape_like(s: str) -> str:
    """Escape LIKE wildcards in user text (default escape char is \\)."""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def autocomplete(conn, query: str, *, generation_id=None, lang=None,
                 country=None, proximity=None, limit=8) -> dict:
    """Prefix-based suggestions. Bounded by the prefix index; min query
    length 2 (1-char queries are too ambiguous to rank responsibly)."""
    gid = retrieve._gen(conn, generation_id)
    q = nz.normalize_text(query)
    if gid is None or len(q) < 2:
        return {"generation_id": gid, "suggestions": [],
                "warnings": ["query too short" if len(q) < 2 else
                             "no active search index"]}
    pre = q[:3] if len(q) >= 3 else q[:2]
    # Candidate selection (GEO-0011): the 3-char prefix key only narrows
    # the index lookup. The FULL query must then match the start of the
    # name or of a later token, and candidates are cut by prominence
    # (population) — not alphabetically — before the LIMIT. Previously a
    # common 3-char key was truncated to its first 400 names by norm, so
    # "shib" returned Shia000.. and never the populous Shibuya.
    like = _escape_like(q)
    # country filter goes into the SQL: applied after the LIMIT the
    # prominence cut could discard every candidate of the requested country
    cfilter, cparams = "", []
    if country:
        cfilter = " AND upper(d.country_code)=%s"
        cparams = [country.upper()[:3]]
    rows = conn.execute(
        "SELECT n.name_id, n.doc_id, n.name, n.norm, n.kind, n.lang,"  # nosec B608  # noqa: S608 — cfilter is a literal; values bound via %s
        " n.script FROM search_name_prefixes p"
        " JOIN search_names n ON n.name_id=p.name_id"
        "  AND n.generation_id=p.generation_id"
        " JOIN search_documents d ON d.doc_id=n.doc_id"
        " WHERE p.generation_id=%s AND p.prefix=%s"
        "   AND (n.norm LIKE %s OR n.norm LIKE %s)" + cfilter +
        " ORDER BY (n.norm LIKE %s) DESC,"
        "          d.population DESC NULLS LAST, n.norm LIMIT %s",
        (gid, pre, like + "%", "% " + like + "%", *cparams, like + "%",
         AUTOCOMPLETE_CANDIDATE_LIMIT)).fetchall()
    # group by doc, keep best (primary > alt) name per doc
    by_doc: dict[str, dict] = {}
    for nid, did, name, norm, kind, lang_, script in rows:
        did = str(did)
        cur = by_doc.get(did)
        rank_k = {"primary": 0, "ascii": 1, "alt": 2}.get(kind, 3)
        if cur is None or rank_k < cur["_rk"]:
            by_doc[did] = {"name_id": str(nid), "doc_id": did,
                           "name": name, "norm": norm, "kind": kind,
                           "lang": lang_, "script": script,
                           "_rk": rank_k}
    # fetch minimal doc context for survivors
    doc_ids = list(by_doc.keys())[:200]
    docs = {}
    if doc_ids:
        for r in conn.execute(
                "SELECT doc_id, entity_id, public_id, entity_class,"
                " feature_type, display_name, country_code,"
                " locality_name, admin1_name, population,"
                " ST_X(point), ST_Y(point)"
                " FROM search_documents WHERE generation_id=%s"
                " AND doc_id = ANY(%s::uuid[])",
                (gid, doc_ids)).fetchall():
            docs[str(r[0])] = r
    sugg = []
    for did, nm in by_doc.items():
        d = docs.get(did)
        if not d:
            continue
        if country and d[6] and str(d[6]).upper()[:3] != \
                country.upper()[:3]:
            continue
        sugg.append({
            "doc_id": did, "entity_id": str(d[1]),
            "public_id": d[2], "name": nm["name"],
            "display_name": d[5], "feature_type": d[4],
            "country_code": d[6], "locality": d[7],
            "admin1": d[8], "entity_class": d[3], "population": d[9],
            "matched_on": nm["kind"], "lang": nm["lang"],
            "script": nm["script"],
            "coordinate": ({"lon": d[10], "lat": d[11]}
                           if d[10] is not None and d[11] is not None
                           else None)})
    # rank: exact-prefix first, then population desc, then name
    def _key(s):
        starts = 0 if s["name"].lower().startswith(q) else 1
        return (starts, -(s["population"] or 0), s["name"].lower())
    sugg.sort(key=_key)
    return {"generation_id": gid, "query": query,
            "suggestions": sugg[:limit]}
