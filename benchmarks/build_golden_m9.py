#!/usr/bin/env python3
"""Build the M9 multilingual search golden set from REAL staged GeoNames
assertions (no hand-written or synthetic names).

For each pilot region it takes the most populous populated places (stable
order: population desc, geonameid), then derives queries of fixed
categories from the places' own source assertions:

  primary     the source primary name, verbatim
  alt_native  a language-tagged alternate name in one of the region's
              languages that differs from the primary (native script /
              endonym), chosen deterministically
  alt_en      an English-tagged alternate that differs from the primary
              (exonym) — cross-lingual retrieval
  folded      primary lower-cased with diacritics/punctuation removed
  typo        primary with one interior character deleted (len >= 7)
  prefix      first 4 characters of the primary (autocomplete). Expected
              = the MOST POPULOUS place (across all pilot regions,
              classes P/A) whose folded name starts with that prefix —
              autocomplete is not asked to guess which of many
              equally-valid completions one random place was

Every row carries its provenance (geoname id, alt_name_id, language,
script) so a failure can be traced to a source assertion. Selection is a
pure function of the staged data (hash-ordered, no RNG), so rebuilding
from the same snapshots reproduces the file byte-for-byte.

Usage:
  python benchmarks/build_golden_m9.py --features-sha SHA --alt-sha SHA \
      --out benchmarks/golden/search_m9.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# region -> (countries, native/endonym languages)
REGIONS = {
    "ch": (["CH"], ["de", "fr", "it", "rm"]),
    "eg": (["EG"], ["ar"]),
    "gr": (["GR"], ["el"]),
    "il": (["IL"], ["he", "ar"]),
    "ke": (["KE"], ["sw"]),
    "jp": (["JP"], ["ja"]),
    "nz": (["NZ"], ["mi"]),
}
POOL = 400            # most populous places considered per region
PER_CATEGORY = {      # queries per region per category
    "primary": 9, "alt_native": 14, "alt_en": 9, "folded": 6,
    "typo": 6, "prefix": 6,
}


def script_of(s: str) -> str:
    """Dominant Unicode script by character-name prefix (stdlib only)."""
    counts: dict[str, int] = {}
    for ch in s:
        if not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        for tag in ("LATIN", "ARABIC", "GREEK", "HEBREW", "CJK", "HIRAGANA",
                    "KATAKANA", "CYRILLIC"):
            if name.startswith(tag):
                key = {"CJK": "han", "HIRAGANA": "kana",
                       "KATAKANA": "kana"}.get(tag, tag.lower())
                counts[key] = counts.get(key, 0) + 1
                break
    return max(counts, key=counts.get) if counts else "other"


def fold(s: str) -> str:
    d = unicodedata.normalize("NFKD", s)
    d = "".join(c for c in d if not unicodedata.combining(c))
    d = "".join(c if c.isalnum() or c.isspace() else " " for c in d.lower())
    return " ".join(d.split())


def h(*parts) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()


def prefix_winners(conn, features_sha: str, plen: int = 4) -> dict:
    """folded prefix -> (geonameid, population): most populous promoted
    (P/A) place in ANY pilot region whose folded name starts with it."""
    ccs = sorted({c for v in REGIONS.values() for c in v[0]})
    best: dict[str, tuple] = {}
    for gid, name, pop in conn.execute(
            "SELECT source_native_id, attributes->>'name',"
            " COALESCE((attributes->>'population')::int, 0)"
            " FROM source_records WHERE adapter='geonames' AND"
            " snapshot_sha256=%s AND attributes->>'country_code'=ANY(%s)"
            " AND attributes->>'feature_class' IN ('P','A')",
            (features_sha, ccs)).fetchall():
        f = fold(name or "")
        if len(f) < plen:
            continue
        pre = f[:plen]
        cur = best.get(pre)
        if cur is None or (pop, -int(gid)) > (cur[1], -int(cur[0])):
            best[pre] = (gid, pop)
    return best


def build(conn, features_sha: str, alt_sha: str) -> list[dict]:
    winners = prefix_winners(conn, features_sha)
    rows: list[dict] = []
    prefix_used: set[str] = set()
    for region, (countries, langs) in REGIONS.items():
        places = conn.execute(
            "SELECT source_native_id, attributes->>'name',"
            " COALESCE((attributes->>'population')::int, 0)"
            " FROM source_records WHERE adapter='geonames'"
            "  AND snapshot_sha256=%s AND attributes->>'country_code'=ANY(%s)"
            "  AND attributes->>'feature_class'='P'"
            "  AND COALESCE((attributes->>'population')::int, 0) > 0"
            " ORDER BY 3 DESC, source_native_id LIMIT %s",
            (features_sha, countries, POOL)).fetchall()
        alts: dict[str, list] = {}
        ids = [p[0] for p in places]
        for r in conn.execute(
                "SELECT source_native_id, alt_name_id, lang, name,"
                " is_preferred FROM source_alt_names WHERE dataset_id="
                "'geonames' AND snapshot_sha256=%s AND source_native_id"
                " = ANY(%s) AND lang IS NOT NULL ORDER BY alt_name_id",
                (alt_sha, ids)).fetchall():
            alts.setdefault(r[0], []).append(r)
        ordered = sorted(places, key=lambda p: h(region, p[0]))
        taken: dict[str, int] = {}
        used: set = set()      # one query per (place, category)

        def emit(cat, gid, query, *, taken=taken, used=used, region=region, **extra):
            if taken.get(cat, 0) >= PER_CATEGORY[cat]:
                return False
            if (gid, cat) in used or not query or len(query) < 2:
                return False
            used.add((gid, cat))
            taken[cat] = taken.get(cat, 0) + 1
            rows.append({"region": region, "category": cat,
                         "query": query, "expect_geoname_id": gid,
                         "script": script_of(query), **extra})
            return True

        for gid, name, _pop in ordered:
            a = alts.get(gid, [])
            native = [x for x in a if x[2] in langs and x[3] != name]
            native.sort(key=lambda x: (not x[4], x[1]))
            en = [x for x in a if x[2] == "en" and x[3] != name
                  and fold(x[3]) != fold(name)]
            en.sort(key=lambda x: (not x[4], x[1]))
            if native:
                emit("alt_native", gid, native[0][3], lang=native[0][2],
                     alt_name_id=native[0][1], primary=name)
            if en:
                emit("alt_en", gid, en[0][3], lang="en",
                     alt_name_id=en[0][1], primary=name)
            emit("primary", gid, name, primary=name)
            if fold(name) != name.lower():
                emit("folded", gid, fold(name), primary=name)
            if len(name) >= 7 and name.isascii():
                i = 2 + int(h("typo", gid)[:4], 16) % (len(name) - 4)
                emit("typo", gid, name[:i] + name[i + 1:], primary=name)
            if len(name) >= 5:
                pre = fold(name)[:4]
                if pre in winners and len(pre) == 4 and \
                        pre not in prefix_used:
                    wid = winners[pre][0]
                    if emit("prefix", wid, pre, primary=None,
                            prefix_rule="most_populous_pa_in_pilot"):
                        prefix_used.add(pre)
    for i, r in enumerate(rows):
        r["id"] = f"m9-{i:04d}"
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features-sha", required=True)
    ap.add_argument("--alt-sha", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from meridian.db import connect
    conn = connect()
    rows = build(conn, a.features_sha, a.alt_sha)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = {"_meta": {
        "name": "meridian-search-golden-m9", "version": "1.0",
        "source": "GeoNames (CC-BY-4.0); This product includes data from "
                  "geonames.org",
        "features_snapshot_sha256": a.features_sha,
        "alt_names_snapshot_sha256": a.alt_sha,
        "regions": {k: v[0] for k, v in REGIONS.items()},
        "queries": len(rows),
        "derivation": "benchmarks/build_golden_m9.py (deterministic)"}}
    with out.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True)
                     + "\n")
    cats: dict = {}
    for r in rows:
        cats[(r["category"])] = cats.get(r["category"], 0) + 1
    print(json.dumps({"queries": len(rows), "by_category": cats}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
