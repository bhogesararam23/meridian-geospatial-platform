"""Explainable deterministic ranking (GEO-0007 / M5, Workstream G).

Transparent weighted scoring over retrieved candidates. Every signal
is recorded so /explain output shows exactly why a result ranked where
it did. Versioned via RANKING_VERSION — weights live here, not in SQL.

Design rules (from the task):
- a same-name result in the wrong country must not outrank an exact
  contextual match on record count alone — country/admin context is a
  strong signal, not a tiebreak after popularity
- name-only fuzzy matches never become 'strong' without corroboration
- no unsupported popularity scores; population/importance only when
  the source supplied them
- ranking 1.2/1.3: a multi-token query must not treat a shared short
  token such as "den" as a match; exact, phrase, and full-query prefix
  hits stay ahead of incidental overlap. Ranking 1.3 also requires full
  distinctive-token coverage when every query token is distinctive.
- ranking 1.4: a comma-separated qualifier is administrative context,
  not extra name tokens. Candidates that do not match that context
  are dropped.
- ranking 1.5: which of its names a source prints as the primary label
  says nothing about which place a query means. A place with no recorded
  population gives up its primary-label advantage when the same name is
  an exact alias of a place in the same country whose source records a
  large population ("Hà Nội" the hamlet vs. the alias of Hanoi).
"""
from __future__ import annotations

import math

from ..observability import get_logger, incr
from . import normalize as nz
from .context import admin_fields_match_context, split_place_context

_log = get_logger(__name__)
_proximity_score_warned = False

WEIGHTS = {
    "exact_primary": 100.0,
    "exact_alt": 80.0,
    "exact_ascii": 70.0,
    "exact_translit": 60.0,
    "exact_other": 50.0,
    "token_coverage": 30.0,      # fraction of query tokens covered
    "prefix_match": 25.0,
    "phrase_match": 15.0,        # all tokens contiguous-ish
    "fuzzy_similarity": 20.0,    # scaled trigram similarity
    "lang_match": 5.0,
    "script_match": 3.0,
    "country_match": 40.0,
    "admin1_match": 15.0,
    "admin2_match": 8.0,
    "bbox_contains": 10.0,
    "proximity": 30.0,           # scaled by distance
    "population": 4.0,           # log-scaled, capped
    "importance": 5.0,
    "feature_prior": 5.0,
}

_PRECISION_BY_TYPE = {
    "address": "address", "postal": "postal",
    "street": "street", "neighbourhood": "neighbourhood",
    "locality": "locality", "region": "admin_area",
    "country": "country", "poi": "poi", "natural": "place",
    "water": "place", "infrastructure": "place", "place": "place",
}

# feature types that receive the exact-match prior
_PLACE_PRIOR_TYPES = frozenset({"locality", "neighbourhood", "country"})

# ranking 1.5 — see demote_unpopulated_homonyms
PROMINENT_ALIAS_POPULATION = 100_000
_HOMONYM_TYPES = frozenset({"locality", "neighbourhood", "poi"})

# minimum score for the top result to be reported as a confident match
CONFIDENT_SCORE = 55.0
# fuzzy-only candidates capped below this unless corroborated
FUZZY_CAP = 45.0
# ranking 1.2 — tokens this long (or longer) carry the query identity
DISTINCTIVE_TOKEN_MIN_LEN = 4


def distinctive_tokens(tokens: set[str] | list[str]) -> set[str]:
    """Identity-bearing query tokens for a multi-token match.

    Tokens of length >= DISTINCTIVE_TOKEN_MIN_LEN win. If every token is
    shorter, the whole set is distinctive and must be covered in full.
    """
    toks = {t for t in tokens if t}
    long = {t for t in toks if len(t) >= DISTINCTIVE_TOKEN_MIN_LEN}
    return long if long else toks


def _name_tokens(names: list[dict]) -> set[str]:
    out: set[str] = set()
    for nm in names:
        out.update((nm.get("norm") or "").split())
        fold = nm.get("fold") or ""
        if fold:
            out.update(fold.split())
        roman = nm.get("roman")
        if roman:
            out.update(nz.normalize_text(roman).split())
    return out


def multi_token_candidate_relevant(
        q: str, qfold: str, names: list[dict], signals: dict) -> bool:
    """Keep exact/phrase/prefix hits; reject short-token-only overlap.

    Single-token queries keep the previous behaviour. Country or
    proximity context cannot rescue a name that does not match.
    """
    qtoks = set(q.split()) if q else set()
    if len(qtoks) < 2:
        return True
    if any(k in signals for k in
           ("exact_name", "phrase_match", "prefix_match")):
        return True
    name_toks = _name_tokens(names)
    distinctive = distinctive_tokens(qtoks)
    fold_toks = set(qfold.split()) if qfold else set()
    folded_distinctive = distinctive_tokens(fold_toks)
    # When every query token is distinctive, a non-exact candidate must
    # cover all of them. Otherwise "Atlantis Prime" would keep a POI
    # named only "Atlantis". Queries that contain a short token keep
    # the weaker "share one distinctive token" rule so "New York City"
    # can still retrieve "York".
    if qtoks and all(len(t) >= DISTINCTIVE_TOKEN_MIN_LEN for t in qtoks):
        if distinctive <= name_toks:
            return True
        return bool(folded_distinctive) and folded_distinctive <= name_toks
    if any(len(t) >= DISTINCTIVE_TOKEN_MIN_LEN for t in qtoks):
        if distinctive & name_toks:
            return True
        return bool(folded_distinctive & name_toks)
    if qtoks <= name_toks:
        return True
    fold_toks = set(qfold.split()) if qfold else set()
    return bool(fold_toks) and fold_toks <= name_toks


def demote_unpopulated_homonyms(scored: list[dict]) -> None:
    """Ranking 1.5: apply the ``unpopulated_homonym`` signal in place.

    An exact match with no recorded population drops to parity with a
    plain alias match: it loses the primary-over-alt advantage and the
    populated-place prior. Population, proximity and country then decide.
    Places with any recorded population, natural features and
    administrative areas keep their scores.

    The change is applied only if a place with a recorded population comes
    out first. Otherwise it would merely promote a different candidate
    that is no better supported, so the 1.4 order stands."""
    exact_alt = WEIGHTS["exact_alt"]
    prominent = {
        r["doc"].get("country_code") for r in scored
        if r["signals"].get("exact_name") == exact_alt
        and (r["doc"].get("population") or 0) >= PROMINENT_ALIAS_POPULATION}
    prominent.discard(None)
    if not prominent:
        return
    penalties: dict[int, float] = {}
    for i, r in enumerate(scored):
        doc, signals = r["doc"], r["signals"]
        exact = signals.get("exact_name", 0.0)
        if (exact >= exact_alt and not doc.get("population")
                and doc.get("feature_type") in _HOMONYM_TYPES
                and doc.get("country_code") in prominent):
            penalty = exact - exact_alt + signals.get("feature_prior", 0.0)
            if penalty:
                penalties[i] = penalty
    if not penalties:
        return
    first = min(
        range(len(scored)),
        key=lambda i: (-(scored[i]["score"] - penalties.get(i, 0.0)),
                       scored[i]["doc"]["public_id"]))
    if not scored[first]["doc"].get("population"):
        return
    for i, penalty in penalties.items():
        scored[i]["signals"]["unpopulated_homonym"] = -penalty
        scored[i]["score"] = round(scored[i]["score"] - penalty, 3)


def _sim(a: str, b: str) -> float:
    """Cheap normalized similarity in [0,1] — used for scoring, not for
    SQL (pg_trgm does retrieval)."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    sa, sb = set(a.split()), set(b.split())
    tok = len(sa & sb) / max(1, len(sa | sb))
    # character 3-gram dice
    def grams(s):
        s = " " + s + " "
        return {s[i:i + 3] for i in range(len(s) - 2)}
    ga, gb = grams(a), grams(b)
    dice = 2 * len(ga & gb) / max(1, len(ga) + len(gb))
    return max(tok, dice)


def _haversine_m(lon1, lat1, lon2, lat2) -> float:
    """Great-circle distance in meters — never Web-Mercator planar."""
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * \
        math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def precision_for(feature_type: str) -> str:
    return _PRECISION_BY_TYPE.get(feature_type, "place")


def rank_candidates(candidates: dict, query: str, *,
                    lang: str | None = None,
                    country: str | None = None,
                    proximity: tuple[float, float] | None = None,
                    viewbox: tuple | None = None,
                    limit: int = 10,
                    explain: bool = False) -> list[dict]:
    """Score + sort candidates. Returns result dicts with optional
    'explain' signal breakdown."""
    place_query, context = split_place_context(query)
    name_query = place_query if context else query
    q = nz.normalize_text(name_query)
    qfold = nz.fold_text(name_query)
    qtoks = set(q.split())
    qscript = nz.script_of(name_query)
    lang or nz._SCRIPT_LANG.get(qscript, "und")

    scored = []
    for did, c in candidates.items():
        doc = c["doc"]
        signals: dict[str, float] = {}
        best_name = None
        best_exact = 0.0
        for nm in c["names"]:
            nn, nf = nm["norm"], nm["fold"]
            if nn == q:
                base = {"primary": 100, "alt": 80, "ascii": 70,
                        "translit": 60}.get(nm["kind"], 50)
                if base > best_exact:
                    best_exact = base
                    best_name = nm
            elif nf and nf == qfold:
                if 65 > best_exact:
                    best_exact = 65
                    best_name = nm
            elif nm.get("roman") and nz.normalize_text(
                    nm["roman"]) == q:
                if 55 > best_exact:
                    best_exact = 55
                    best_name = nm
        if best_exact:
            signals["exact_name"] = best_exact
        # token coverage across the best-matching name
        cov = 0.0
        phrase = False
        for nm in c["names"]:
            nt = set(nm["norm"].split())
            if qtoks:
                cov = max(cov, len(qtoks & nt) / len(qtoks))
            if q and q in nm["norm"]:
                phrase = True
        if cov:
            signals["token_coverage"] = WEIGHTS["token_coverage"] * cov
        if phrase:
            signals["phrase_match"] = WEIGHTS["phrase_match"]
        # prefix: name starts with the query. The reverse case (query
        # starts with a shorter name) is kept only for single-token
        # queries. Otherwise "Atlantis Prime" would treat a POI named
        # "Atlantis" as a prefix hit.
        for nm in c["names"]:
            nn = nm["norm"]
            if nn.startswith(q) or (
                    len(qtoks) == 1 and len(nn) <= len(q)
                    and q.startswith(nn)):
                signals["prefix_match"] = WEIGHTS["prefix_match"]
                break
        # fuzzy similarity (already retrieved via trgm)
        sim = 0.0
        for nm in c["names"]:
            sim = max(sim, _sim(nm["norm"], q),
                      _sim(nm.get("fold") or "", qfold))
        if sim > 0.55 and "exact_name" not in signals:
            signals["fuzzy_similarity"] = WEIGHTS["fuzzy_similarity"] * sim
        # language/script — best across ALL name variants, not just
        # the first (a doc's primary may be 'und' while an alt carries
        # the queried language)
        for nm in c["names"]:
            if lang and nm["lang"] == lang:
                signals["lang_match"] = WEIGHTS["lang_match"]
            if nm["script"] == qscript and qscript != "zyyy":
                signals["script_match"] = WEIGHTS["script_match"]
            if "lang_match" in signals and "script_match" in signals:
                break
        # context
        if country and doc.get("country_code") and \
                doc["country_code"].upper()[:3] == country.upper()[:3]:
            signals["country_match"] = WEIGHTS["country_match"]
        if viewbox and doc.get("bbox"):
            from .bboxutil import overlaps_any
            boxes = viewbox if isinstance(viewbox, list) else [viewbox]
            if overlaps_any(doc["bbox"], boxes):
                signals["bbox_contains"] = WEIGHTS["bbox_contains"]
        if proximity and doc.get("point") is not None:
            try:
                plon, plat = doc["point"]
                d = _haversine_m(plon, plat,
                                 proximity[0], proximity[1])
                signals["proximity"] = WEIGHTS["proximity"] * max(
                    0.0, 1.0 - d / 500_000.0)
            except (TypeError, ValueError):
                global _proximity_score_warned
                incr("search.rank.proximity_error")
                if not _proximity_score_warned:
                    _proximity_score_warned = True
                    _log.warning(
                        "proximity scoring skipped for malformed document "
                        "point; further occurrences counted only",
                        exc_info=True,
                    )
        # importance/population (only when source supplied)
        if doc.get("population"):
            signals["population"] = WEIGHTS["population"] * min(
                1.0, math.log10(doc["population"] + 1) / 7.0)
        if doc.get("importance"):
            signals["importance"] = WEIGHTS["importance"] * min(
                1.0, doc["importance"])
        # feature-type prior (ranking 1.1): when the query EXACTLY names
        # the candidate, prefer populated places over admin areas that
        # merely share the name. Measured on the M9 golden set: for
        # alt-name queries the log-scaled population term (<= 4 pts)
        # decided the tie, so "Lucerne" returned the Kanton (416k) above
        # the city (82k), "Berne" -> Canton de Berne, "Losanna" ->
        # Lausanne District, "Κως" -> Dodecanese. The prior only applies
        # with an exact name match, so a query that names the region
        # ("Kanton Luzern") still returns it first.
        if "exact_name" in signals and \
                doc.get("feature_type") in _PLACE_PRIOR_TYPES:
            signals["feature_prior"] = WEIGHTS["feature_prior"]

        # ranking 1.2: drop incidental multi-token overlap (e.g. query
        # "den haag" vs a name that only contains the token "den")
        if not multi_token_candidate_relevant(
                q, qfold, c["names"], signals):
            continue
        # Prefix retrieval keys on the first 3 characters, so "Bergen"
        # can load "Beverwijk". Country or admin context must not keep
        # a candidate that has no name evidence for the place text.
        if not any(k in signals for k in (
                "exact_name", "prefix_match", "phrase_match",
                "token_coverage", "fuzzy_similarity")):
            continue

        # ranking 1.4: comma context is a filter, not a name token.
        if context:
            if not (c.get("context_match")
                    or admin_fields_match_context(doc, context)):
                continue
            if doc.get("admin2_name") and nz.fold_text(
                    doc.get("admin2_name")) == nz.fold_text(context):
                signals["admin2_match"] = WEIGHTS["admin2_match"]
            else:
                signals["admin1_match"] = WEIGHTS["admin1_match"]

        total = sum(signals.values())
        # fuzzy-only results capped — a name-only fuzzy hit is not a
        # strong geographic match
        has_exact = "exact_name" in signals
        has_ctx = any(k in signals for k in
                      ("country_match", "admin1_match", "proximity",
                       "bbox_contains"))
        if not has_exact and "fuzzy_similarity" in signals and \
                not has_ctx:
            total = min(total, FUZZY_CAP)
        scored.append({
            "doc_id": did, "doc": doc, "score": round(total, 3),
            "signals": signals,
            "matched_name": ({"name": best_name["name"],
                              "kind": best_name["kind"],
                              "lang": best_name["lang"],
                              "script": best_name["script"]}
                             if best_name else
                             (c["names"][0] and {
                                 "name": c["names"][0]["name"],
                                 "kind": c["names"][0]["kind"],
                                 "lang": c["names"][0]["lang"],
                                 "script": c["names"][0]["script"]}
                              if c["names"] else None)),
            "confidence": ("high" if total >= CONFIDENT_SCORE and
                           (has_exact or has_ctx) else
                           "medium" if total >= 30 else "low"),
            "precision": precision_for(doc["feature_type"]),
        })
    demote_unpopulated_homonyms(scored)
    scored.sort(key=lambda r: (-r["score"], r["doc"]["public_id"]))
    return scored[:limit]


def suggestion_order(query_norm: str, suggestion: dict) -> tuple:
    """Sort key for one autocomplete suggestion (lowest first).

    Names that start with the typed text come before names where a later
    word does. Inside each group the order is log10 of the population,
    plus 1 when the typed text is the whole name and 1 more when that name
    belongs to a settlement. "Cairo" then lists the city above the
    governorate and Greater Cairo, while "Osa" still lists Osaka above a
    hamlet called Osa. An alias of up to three ASCII letters gets no such
    credit: it is usually a transport code, and the text is probably still
    being typed."""
    norm = nz.normalize_text(suggestion["name"])
    score = math.log10((suggestion.get("population") or 0) + 1)
    short_alias = (len(norm) <= 3 and norm.isascii()
                   and suggestion.get("matched_on") == "alt")
    if norm == query_norm and not short_alias:
        score += 1.0
        if suggestion.get("feature_type") in _PLACE_PRIOR_TYPES:
            score += 1.0
    return (not norm.startswith(query_norm), -score, norm)
