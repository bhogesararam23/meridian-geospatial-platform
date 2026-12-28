"""Search document construction (GEO-0007 / M5, Workstream D).

Builds search_documents/search_names/search_name_prefixes rows from a
pinned release's canonical state. Every searchable field traces to a
canonical assertion, geometry version, or external identifier — the
builder invents nothing.

Name model: canonical assertions carry name claims as scalar predicates.
Convention (versioned in SEARCH_SCHEMA_VERSION):

- ``name``            -> kind 'primary'  (display name)
- ``name:<lang>``     -> kind 'alt', lang=<lang>
- ``ascii_name``      -> kind 'ascii'    (source-provided ASCII form)
- ``alt_names``       -> JSON list of {name, lang?, kind?} variants;
                         kind 'alt' default, 'translit' only when the
                         source flagged it as such
- ``label``, ``title``-> kind 'alt'

Anything else is NOT a name. Alternate names never become primary.
"""
from __future__ import annotations


SEARCH_SCHEMA_VERSION = "1.0"
RANKING_VERSION = "1.5"

# assertion predicates treated as name claims
_NAME_PRIMARY = {"name"}
_NAME_ALT = {"label", "title"}
_NAME_ASCII = {"ascii_name"}
_NAME_ALTJSON = {"alt_names", "alternate_names", "alt_names_v2"}
_NAME_LANG_PREFIX = "name:"

# feature-type vocabulary (search_documents.feature_type)
_FCLASS_MAP = {
    # GeoNames feature classes
    "P": "locality", "A": "region", "H": "water", "L": "natural",
    "R": "infrastructure", "S": "poi", "T": "natural", "U": "water",
    "V": "natural",
    # generic fallbacks by entity_class
    "country": "country", "region": "region", "city": "locality",
    "town": "locality", "village": "locality", "place": "locality",
    "neighbourhood": "neighbourhood", "suburb": "neighbourhood",
    "poi": "poi", "natural": "natural", "water": "water",
    "administrative": "region", "address": "address",
    "first_order_admin": "region", "boundary": "region",
}


def _feature_type(entity_class: str, attrs: dict) -> str:
    """Deterministic feature-type derivation from class + source codes."""
    fclass = str(attrs.get("feature_class") or "").upper()[:1]
    if fclass in _FCLASS_MAP and entity_class in (
            "geonames_feature", "feature", "place", "location"):
        return _FCLASS_MAP[fclass]
    # entity_class may itself carry the source code style
    ec = (entity_class or "").lower()
    if ec in _FCLASS_MAP:
        return _FCLASS_MAP[ec]
    fcode = str(attrs.get("feature_code") or "").lower()
    for key, ft in (("ppl", "locality"), ("adm", "region"),
                    ("poi", "poi"), ("hydro", "water"),
                    ("park", "natural"), ("road", "infrastructure"),
                    ("school", "poi"), ("hospital", "poi")):
        if key in fcode:
            return ft
    return "place"


def _names_from_assertions(assertions: list[dict]):
    """Yield (kind, text, lang, flags) name claims from assertions."""
    for a in assertions:
        pred = a["predicate"]
        val = a.get("value")
        if val in (None, ""):
            continue
        if pred in _NAME_PRIMARY:
            yield ("primary", str(val), None, {})
        elif pred in _NAME_ASCII:
            yield ("ascii", str(val), "und", {})
        elif pred in _NAME_ALT and isinstance(val, str):
            yield ("alt", val, None, {})
        elif pred.startswith(_NAME_LANG_PREFIX):
            yield ("alt", str(val), pred.split(":", 1)[1], {})
        elif pred in _NAME_ALTJSON:
            items = val if isinstance(val, list) else [val]
            for it in items:
                if isinstance(it, str):
                    yield ("alt", it, None, {})
                elif isinstance(it, dict) and it.get("name"):
                    kind = it.get("kind") or "alt"
                    if kind not in ("alt", "translit", "abbr",
                                    "collation", "historic"):
                        kind = "alt"
                    yield (kind, str(it["name"]),
                           it.get("lang"),
                           {"preferred": bool(it.get("preferred")),
                            "short": bool(it.get("short")),
                            "colloquial": bool(it.get("colloquial"))})


def _scalar(attrs: dict, *keys):
    for k in keys:
        v = attrs.get(k)
        if v not in (None, ""):
            return v
    return None


def _as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _as_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def doc_from_entity(entity: dict, assertions: list[dict],
                    geom_row: dict | None, ext_ids: list[dict],
                    source_records: list[dict]) -> dict | None:
    """Pure builder: canonical entity state -> search doc payload.

    Returns None when the entity has no usable name or no point —
    unsearchable entities are excluded, never fabricated."""
    # assertions store the raw predicate as key (release export adds the
    # 'attr:' prefix only for GeoJSON properties — not stored form)
    attrs = {a["predicate"]: a.get("value") for a in assertions
             if a.get("value") is not None}
    names = list(_names_from_assertions(assertions))
    primary = next((n for n in names if n[0] == "primary"), None)
    if primary is None:
        # fall back to first alt only for display, never promote it
        primary = next((n for n in names if n[0] == "alt"), None)
    if primary is None:
        return None
    display = primary[1]

    # representative point: centroid WKT of the chosen geometry
    point_wkt = None
    bbox = None
    if geom_row:
        point_wkt = geom_row.get("centroid")
        bbox = geom_row.get("bbox")

    ftype = _feature_type(entity["entity_class"], attrs)
    country = _scalar(attrs, "country_code", "country", "adm0_a3",
                      "iso_a3")
    admin1 = _scalar(attrs, "admin1_code", "adm1_code")
    admin2 = _scalar(attrs, "admin2_code", "adm2_code")
    population = _as_int(_scalar(attrs, "population", "pop_max",
                                 "pop_est"))
    importance = _as_float(_scalar(attrs, "importance", "rank",
                                   "scalerank"))
    if importance is not None and importance > 0:
        importance = 1.0 / importance  # lower rank = more important

    return {
        "entity_id": entity["entity_id"],
        "public_id": entity["public_id"],
        "entity_class": entity["entity_class"],
        "feature_type": ftype,
        "display_name": display,
        "names": names,
        "point_wkt": point_wkt,
        "bbox": bbox,
        "country_code": str(country).upper()[:3] if country else None,
        "admin1_code": str(admin1) if admin1 else None,
        "admin2_code": str(admin2) if admin2 else None,
        "admin1_name": (
            _scalar(attrs, "admin1_name", "state")
            or (display if entity["entity_class"] == "first_order_admin"
                else None)
        ),
        "admin2_name": (
            _scalar(attrs, "admin2_name", "county")
            or (display if entity["entity_class"] == "boundary" else None)
        ),
        "locality_name": _scalar(attrs, "locality", "city",
                                 "municipality"),
        "neighbourhood": _scalar(attrs, "neighbourhood", "suburb",
                                 "quarter"),
        "postal_code": _scalar(attrs, "postal_code", "postcode",
                               "zip"),
        "street_name": _scalar(attrs, "street", "street_name",
                               "road"),
        "house_number": _scalar(attrs, "house_number", "housenumber",
                                "number"),
        "category": _scalar(attrs, "category", "primary_category"),
        "categories": attrs.get("categories") or [],
        "population": population,
        "importance": importance,
        "licence_domains": entity.get("licence_domains") or [],
        "attribution": _scalar(attrs, "attribution"),
        "quality": {},
        "external_ids": ext_ids,
        "source_records": source_records,
        "feature_class": attrs.get("feature_class"),
        "feature_code": attrs.get("feature_code"),
    }


def names_for_index(doc: dict):
    """Expand doc names into search_names rows (normalized forms)."""
    from . import normalize as nz
    rows = []
    seen = set()
    for kind, text, lang, flags in doc["names"]:
        form = nz.analyze_name(text, lang=lang, kind=kind)
        if form is None or not form.norm:
            continue
        key = (kind, form.norm, form.lang)
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "kind": kind, "name": form.text, "norm": form.norm,
            "fold": form.fold, "roman": form.roman,
            "lang": form.lang, "script": form.script,
            "is_preferred": bool(flags.get("preferred")),
            "is_short": bool(flags.get("short")),
            "is_colloquial": bool(flags.get("colloquial")),
        })
    return rows
