"""Regional promotion step: staged GeoNames -> region-scoped, alt-name
enriched staged records that feed the GOVERNED ingest pipeline.

Staging (``source_records`` adapter ``geonames``, ``source_alt_names``)
is immutable. This step never edits it: it *derives* a new staged view
(adapter ``geonames-staged``) for one region (countries x feature
classes x optional population floor), attaching language-tagged alt
names set-based in SQL. Canonical entities are then created by the
normal map -> match -> quality -> propose -> verify -> decide stages, so
rights checks, proposals and policy decisions still gate every write.

Why derive instead of mutating: licence/provenance stay bound to the
original snapshot rows; re-running is idempotent on the same dedup key;
the alt-name selection policy is recorded per record.
"""
from __future__ import annotations

import hashlib
import json

from ..extract import adapters

ADAPTER = "geonames-staged"          # family; actual adapter id is per region
ADAPTER_VERSION = "1.0"

# GeoNames isolanguage values that are identifiers/links, not names.
# Kept verbatim in staging; never promoted as searchable names.
NON_NAME_CODES = ["wkdt", "link", "post", "unlc", "lauc", "uicn", "geoid",
                  "nuts", "tcid"]
# name-bearing pseudo-languages: promoted WITHOUT a language tag
UNTAGGED_NAME_CODES = ["iata", "icao", "faac", "abbr", "piny", "phon",
                       "fr_1793"]

MAX_ALT_PER_FEATURE = 200   # global cap
MAX_ALT_PER_LANG = 3        # per-language cap before the global cap


def selection_policy() -> dict:
    return {"adapter": ADAPTER, "version": ADAPTER_VERSION,
            "non_name_codes_excluded": NON_NAME_CODES,
            "untagged_name_codes": UNTAGGED_NAME_CODES,
            "max_alt_per_feature": MAX_ALT_PER_FEATURE,
            "max_alt_per_lang": MAX_ALT_PER_LANG,
            "order": "preferred first, then source alt_name_id"}


def region_key(countries, classes, min_population,
               alt_snapshot: str | None = None) -> str:
    """Identity of a derived regional view. Includes the alt-names
    snapshot: a refreshed alt snapshot is a DIFFERENT view (otherwise the
    dedup key would silently keep the old names)."""
    h = hashlib.sha256(json.dumps(
        {"c": sorted(c.upper() for c in countries),
         "f": sorted(c.upper() for c in classes) if classes else None,
         "p": min_population,
         "a": (alt_snapshot or "")[:16] or None},
        sort_keys=True).encode()).hexdigest()[:12]
    return h


def materialize_region(conn, *, dataset_id: str, feature_snapshot: str,
                       alt_snapshot: str | None, licence_domain: str,
                       countries: list[str],
                       feature_classes: list[str] | None = None,
                       min_population: int | None = None,
                       actor: str = "ingest/region") -> dict:
    """Derive the region's staged records. Idempotent; returns an
    ``extract``-shaped output so downstream pipeline stages can scope
    on (dataset, snapshot, adapter, adapter_version)."""
    if not countries:
        raise ValueError("countries required")
    from ..canonical.service import CanonicalService
    svc = CanonicalService(conn, actor=actor)
    ccs = [c.upper() for c in countries]
    # Scope identity downstream is (dataset, snapshot, adapter, version).
    # Regions share dataset+snapshot, so the adapter id MUST be
    # region-specific or every region's workflow would re-process every
    # other region's records (observed during the first pilot attempt).
    adapter_id = (f"{ADAPTER}:"
                  f"{region_key(countries, feature_classes, min_population, alt_snapshot)}")
    run_id = svc.begin_extraction(feature_snapshot, dataset_id, adapter_id,
                                  ADAPTER_VERSION,
                                  adapters.SCHEMA_MAP_VERSION)
    fcs = [c.upper() for c in feature_classes] if feature_classes else None
    params = {
        "run": run_id, "ds": dataset_id, "fsnap": feature_snapshot,
        "asnap": alt_snapshot, "dom": licence_domain, "ccs": ccs,
        "fcs": fcs, "minpop": min_population,
        "ver": adapters.ADAPTERS["geonames"]["version"],
        "adapter": adapter_id, "aver": ADAPTER_VERSION,
        "nonname": NON_NAME_CODES, "untagged": UNTAGGED_NAME_CODES,
        "maxl": MAX_ALT_PER_LANG, "maxf": MAX_ALT_PER_FEATURE,
        "polid": f"{ADAPTER}/{ADAPTER_VERSION}",
    }
    cur = conn.execute(
        """
        INSERT INTO source_records (run_id, dataset_id, snapshot_sha256,
            source_native_id, record_locator, attributes, geometry_wkb,
            geometry_format, source_crs, axis_order, licence_domain,
            adapter, adapter_version)
        SELECT %(run)s::uuid, sr.dataset_id, sr.snapshot_sha256,
               sr.source_native_id,
               'geonames-staged:' || left(sr.snapshot_sha256, 16) || ':' ||
                   sr.source_native_id,
               sr.attributes || COALESCE(a.v, '{}'::jsonb)
                   || jsonb_build_object('alt_policy', %(polid)s::text)
                   || CASE WHEN %(asnap)s::text IS NULL THEN '{}'::jsonb
                           ELSE jsonb_build_object('alt_snapshot',
                                                   %(asnap)s::text) END,
               sr.geometry_wkb, sr.geometry_format, sr.source_crs,
               sr.axis_order, sr.licence_domain, %(adapter)s, %(aver)s
          FROM source_records sr
          LEFT JOIN LATERAL (
                SELECT jsonb_strip_nulls(jsonb_build_object(
                         'alt_names_v2', jsonb_agg(entry ORDER BY rk),
                         'alt_names_v2_total', max(total))) AS v
                  FROM (
                    SELECT entry, rk, total FROM (
                      SELECT jsonb_strip_nulls(jsonb_build_object(
                               'name', n.name,
                               'lang', CASE WHEN n.lang = ANY(%(untagged)s)
                                            THEN NULL ELSE n.lang END,
                               'preferred', CASE WHEN n.is_preferred
                                                 THEN true END,
                               'short', CASE WHEN n.is_short THEN true END,
                               'colloquial', CASE WHEN n.is_colloquial
                                                  THEN true END,
                               'kind', CASE WHEN n.is_historic
                                            THEN 'historic' END)) AS entry,
                             row_number() OVER (
                               ORDER BY n.is_preferred DESC, n.alt_name_id
                             ) AS rk,
                             row_number() OVER (
                               PARTITION BY n.lang
                               ORDER BY n.is_preferred DESC, n.alt_name_id
                             ) AS lang_rk,
                             count(*) OVER () AS total
                        FROM source_alt_names n
                       WHERE n.dataset_id = sr.dataset_id
                         AND n.snapshot_sha256 = %(asnap)s
                         AND n.source_native_id = sr.source_native_id
                         AND (n.lang IS NULL OR NOT n.lang = ANY(%(nonname)s))
                         -- licence isolation: alt names never cross domains
                         AND n.licence_domain = sr.licence_domain
                    ) q
                    WHERE lang_rk <= %(maxl)s
                    ORDER BY rk LIMIT %(maxf)s
                  ) z
               ) a ON true
         WHERE sr.dataset_id = %(ds)s
           AND sr.snapshot_sha256 = %(fsnap)s
           AND sr.adapter = 'geonames'
           AND sr.adapter_version = %(ver)s
           AND sr.attributes->>'country_code' = ANY(%(ccs)s)
           AND (%(fcs)s::text[] IS NULL
                OR sr.attributes->>'feature_class' = ANY(%(fcs)s))
           AND (%(minpop)s::int IS NULL
                OR sr.attributes->>'feature_class' <> 'P'
                OR COALESCE((sr.attributes->>'population')::int, 0)
                   >= %(minpop)s)
        ON CONFLICT (dataset_id, snapshot_sha256, source_native_id, adapter,
                     adapter_version) WHERE adapter IS NOT NULL DO NOTHING
        """, params)
    inserted = cur.rowcount
    excluded = 0
    if alt_snapshot:
        excluded = conn.execute(
            "SELECT count(*) FROM source_alt_names n JOIN source_records sr"
            " ON sr.dataset_id=n.dataset_id AND"
            " sr.source_native_id=n.source_native_id WHERE"
            " n.snapshot_sha256=%s AND sr.adapter=%s AND"
            " sr.adapter_version=%s AND sr.snapshot_sha256=%s AND"
            " n.licence_domain <> sr.licence_domain",
            (alt_snapshot, adapter_id, ADAPTER_VERSION,
             feature_snapshot)).fetchone()[0]
    total = conn.execute(
        "SELECT count(*) FROM source_records WHERE dataset_id=%s AND"
        " snapshot_sha256=%s AND adapter=%s AND adapter_version=%s"
        " AND attributes->>'country_code' = ANY(%s)",
        (dataset_id, feature_snapshot, adapter_id, ADAPTER_VERSION, ccs)
    ).fetchone()[0]
    svc.finish_extraction(run_id, "completed", total, inserted, 0,
                          warnings=[])
    conn.commit()
    return {"run_id": run_id, "snapshot_sha256": feature_snapshot,
            "dataset_id": dataset_id, "adapter": adapter_id,
            "adapter_version": ADAPTER_VERSION,
            "records_accepted": inserted, "records_rejected": 0,
            "records_in_region": total, "alt_snapshot_sha256": alt_snapshot,
            "alt_names_excluded_licence": excluded,
            "countries": ccs, "feature_classes": fcs,
            "min_population": min_population, "warnings": []}
