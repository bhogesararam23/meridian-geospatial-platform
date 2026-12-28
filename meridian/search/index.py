"""Search index generations: build, validate, activate, rollback
(GEO-0007 / M5, Workstream K).

Generations are immutable derived artifacts pinned to a release
(release_id + manifest sha256 + schema/normalization/ranking versions).
Build is idempotent and resumable: every insert is keyed so a crashed
stage re-run produces identical rows (ON CONFLICT DO NOTHING).

Activation is atomic within one transaction: the outgoing active
generation is retired and the incoming one activated together, guarded
by validation. Rollback = activate a previously retired generation.
"""
from __future__ import annotations

import json

from .documents import (SEARCH_SCHEMA_VERSION, RANKING_VERSION,
                        names_for_index)
from . import normalize as nz

BATCH = 500


class SearchIndexError(Exception):
    pass


def _release_entity_ids(conn, release_id: str) -> tuple[str, list[str],
                                                       dict]:
    row = conn.execute(
        "SELECT release_key, manifest, manifest_sha256 FROM releases"
        " WHERE release_id=%s", (release_id,)).fetchone()
    if not row:
        raise SearchIndexError(f"release {release_id} not found")
    rkey, manifest, msha = row
    ids = sorted((manifest or {}).get("canonical_state", {}).keys())
    return rkey, ids, {"manifest_sha256": msha, "release_key": rkey}


def _filter_by_country(conn, eids: list[str], countries: list[str]
                       ) -> list[str]:
    """Entities whose current country_code assertion is in `countries`
    (release canonical_state order preserved)."""
    ccs = [c.upper() for c in countries]
    keep: set[str] = set()
    for i in range(0, len(eids), 5000):
        chunk = eids[i:i + 5000]
        for r in conn.execute(
                "SELECT DISTINCT subject_id FROM assertions"
                " WHERE subject_type='entity' AND predicate='country_code'"
                "  AND status='current' AND superseded_at IS NULL"
                "  AND upper(value #>> '{}') = ANY(%s)"
                "  AND subject_id = ANY(%s)", (ccs, chunk)).fetchall():
            keep.add(str(r[0]))
    return [e for e in eids if e in keep]


def start_generation(conn, release_id: str, actor: str,
                     scope: str = "global",
                     countries: list[str] | None = None) -> str:
    """Create a 'building' generation pinned to the release manifest.

    scope='global' covers the whole release; any other scope is a named
    region and REQUIRES `countries` (ISO alpha-2)."""
    from ..canonical import ids as _ids
    if scope == "global":
        if countries:
            raise SearchIndexError("global scope cannot list countries")
        countries = None
    else:
        if not countries:
            raise SearchIndexError(
                f"regional scope {scope!r} requires countries")
        countries = sorted({c.strip().upper() for c in countries if c})
        if not all(len(c) == 2 and c.isalpha() for c in countries):
            raise SearchIndexError("countries must be ISO alpha-2 codes")
    rkey, eids, meta = _release_entity_ids(conn, release_id)
    if countries:
        eids = _filter_by_country(conn, eids, countries)
    if not eids:
        raise SearchIndexError(
            "release canonical_state is empty" if not countries else
            f"no entities in release for countries {countries}")
    gid = str(_ids.uuid7())
    conn.execute(
        "INSERT INTO search_index_generations (generation_id,"
        " release_id, release_manifest_sha256, search_schema_version,"
        " normalization_version, ranking_version, created_by, stats,"
        " scope, scope_countries)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (gid, release_id, meta["manifest_sha256"], SEARCH_SCHEMA_VERSION,
         nz.NORMALIZATION_VERSION, RANKING_VERSION, actor,
         json.dumps({"release_key": rkey, "entities": len(eids)}),
         scope, countries))
    return gid


def _entity_rows(conn, entity_ids: list[str]):
    """Stream entities + assertions + chosen geometry + ext ids +
    source records for the release scope."""
    for i in range(0, len(entity_ids), BATCH):
        chunk = entity_ids[i:i + BATCH]
        ents = {str(r[0]): {
                    "entity_id": str(r[0]), "entity_class": r[1],
                    "public_id": r[2],
                    "licence_domains": list(r[3] or [])}
                for r in conn.execute(
            "SELECT entity_id, entity_class, public_id, licence_domains"
            " FROM entities WHERE entity_id = ANY(%s::uuid[])",
            (chunk,)).fetchall()}
        # assertions (current, unsuperseded)
        assertions: dict[str, list] = {e: [] for e in ents}
        for r in conn.execute(
                "SELECT subject_id, predicate, value, licence_domains"
                " FROM assertions WHERE subject_type='entity'"
                "  AND status='current' AND superseded_at IS NULL"
                "  AND subject_id = ANY(%s)"
                " ORDER BY subject_id, predicate", (chunk,)).fetchall():
            assertions.setdefault(str(r[0]), []).append({
                "predicate": r[1], "value": r[2],
                "licence_domains": list(r[3] or [])})
        # geometry: pick ONE per entity — 'valid' covering today else
        # newest valid (mirrors release export rule)
        geoms: dict[str, dict] = {}
        today = __import__("datetime").date.today().isoformat()
        for r in conn.execute(
                "SELECT entity_id, geometry_version_id, geom_type,"
                " validity, ST_AsText(ST_Centroid(geom)) AS centroid,"
                " ST_XMin(geom) mnx, ST_YMin(geom) mny,"
                " ST_XMax(geom) mxx, ST_YMax(geom) mxy,"
                " ST_AsText(geom) AS wkt, ST_GeometryType(geom) gt"
                " FROM geometry_versions"
                " WHERE superseded_at IS NULL AND validity='valid'"
                "  AND entity_id = ANY(%s::uuid[])"
                " ORDER BY entity_id,"
                "  (valid_from <= %s AND (valid_to IS NULL"
                "   OR valid_to > %s)) DESC,"
                "  valid_from DESC NULLS LAST",
                (chunk, today, today)).fetchall():
            eid = str(r[0])
            cur = geoms.get(eid)
            if cur is None:
                geoms[eid] = {"wkt": r[9], "centroid": r[4],
                              "bbox": (r[5], r[6], r[7], r[8]),
                              "gt": r[10]}
                continue
            # prefer polygon > line > point for context? keep FIRST
            # covering-today else newest — ordering approximates; the
            # release rule prefers covering window, applied below via
            # a second pass only when needed. For search docs any valid
            # representative geometry suffices (point = centroid).
        # external ids
        ext: dict[str, list] = {e: [] for e in ents}
        for r in conn.execute(
                "SELECT entity_id, namespace, external_id, status"
                " FROM external_identifier_mappings"
                " WHERE entity_id = ANY(%s::uuid[])", (chunk,)).fetchall():
            if r[3] == "confirmed":
                ext.setdefault(str(r[0]), []).append(
                    {"namespace": r[1], "external_id": r[2]})
        # source records via provenance
        srcs: dict[str, list] = {e: [] for e in ents}
        for r in conn.execute(
                "SELECT pl.to_id, sr.source_record_id, sr.dataset_id,"
                " sr.source_native_id FROM provenance_links pl"
                " JOIN source_records sr ON sr.source_record_id=pl.from_id"
                "  AND pl.from_type='source_record'"
                " WHERE pl.to_type='entity' AND pl.relation='derived_from'"
                "  AND pl.to_id = ANY(%s::uuid[])", (chunk,)).fetchall():
            srcs.setdefault(str(r[0]), []).append({
                "source_record_id": str(r[1]), "dataset_id": r[2],
                "source_native_id": r[3]})
        for eid, ent in ents.items():
            yield eid, ent, assertions.get(eid, []), geoms.get(eid), \
                ext.get(eid, []), srcs.get(eid, [])


def _named_entity_ids(conn, generation_id: str) -> set[str]:
    """Entities already fully indexed in this generation.

    A crashed build checkpoints every BATCH docs, so a resumed run can
    skip those rows instead of replaying one name/source insert per
    already-written document.
    """
    return {
        str(r[0]) for r in conn.execute(
            "SELECT d.entity_id FROM search_documents d"
            " WHERE d.generation_id=%s AND EXISTS ("
            "  SELECT 1 FROM search_names n"
            "  WHERE n.generation_id=d.generation_id AND n.doc_id=d.doc_id)",
            (generation_id,)).fetchall()
    }


def _generation_row_counts(conn, generation_id: str) -> tuple[int, int, int]:
    docs = conn.execute(
        "SELECT count(*) FROM search_documents WHERE generation_id=%s",
        (generation_id,)).fetchone()[0]
    names = conn.execute(
        "SELECT count(*) FROM search_names WHERE generation_id=%s",
        (generation_id,)).fetchone()[0]
    prefixes = conn.execute(
        "SELECT count(*) FROM search_name_prefixes WHERE generation_id=%s",
        (generation_id,)).fetchone()[0]
    return int(docs), int(names), int(prefixes)


def _insert_doc(conn, generation_id: str, doc: dict) -> str | None:
    """Insert document row idempotently; returns doc_id or None when the
    entity was already indexed in this generation."""
    cur = conn.execute(
        "INSERT INTO search_documents (generation_id, entity_id,"
        " public_id, entity_class, feature_type, display_name, point,"
        " geom, minx, miny, maxx, maxy, country_code, admin1_code,"
        " admin2_code, admin1_name, admin2_name, locality_name,"
        " neighbourhood, postal_code, street_name, house_number,"
        " category, categories, population, importance, licence_domains,"
        " attribution, quality, source_versions)"
        " VALUES (%s,%s,%s,%s,%s,%s,"
        "  CASE WHEN %s::text IS NULL THEN NULL ELSE"
        "   ST_Centroid(ST_GeomFromText(%s,4326)) END,"
        "  CASE WHEN %s::text IS NULL THEN NULL ELSE"
        "   ST_GeomFromText(%s,4326) END,"
        "  %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"
        "  %s,%s,%s,%s,%s,%s,%s,%s)"
        " ON CONFLICT (generation_id, entity_id) DO NOTHING"
        " RETURNING doc_id",
        (generation_id, doc["entity_id"], doc["public_id"],
         doc["entity_class"], doc["feature_type"], doc["display_name"],
         doc.get("point_wkt"), doc.get("point_wkt"),
         doc.get("wkt"), doc.get("wkt"),
         *(doc.get("bbox") or (None,) * 4),
         doc.get("country_code"), doc.get("admin1_code"),
         doc.get("admin2_code"), doc.get("admin1_name"),
         doc.get("admin2_name"), doc.get("locality_name"),
         doc.get("neighbourhood"), doc.get("postal_code"),
         doc.get("street_name"), doc.get("house_number"),
         doc.get("category"), doc.get("categories") or [],
         doc.get("population"), doc.get("importance"),
         doc.get("licence_domains") or [],
         json.dumps(doc.get("attribution") or {}),
         json.dumps(doc.get("quality") or {}),
         json.dumps({"external_ids": doc.get("external_ids") or [],
                     "feature_class": doc.get("feature_class"),
                     "feature_code": doc.get("feature_code")})))
    row = cur.fetchone()
    if row:
        return str(row[0])
    row = conn.execute(
        "SELECT doc_id FROM search_documents"
        " WHERE generation_id=%s AND entity_id=%s",
        (generation_id, doc["entity_id"])).fetchone()
    return str(row[0]) if row else None


def _insert_names(conn, generation_id: str, doc_id: str, doc: dict
                  ) -> list[tuple[str, str]]:
    """Insert a document's names; returns its (prefix, name_id) rows for
    the caller to write with ``_flush_pending``."""
    name_rows = names_for_index(doc)
    if not name_rows:
        return []
    # One INSERT per document, not one round-trip per alt name.
    # GeoNames dumps otherwise dominate regional index builds.
    inserted = conn.execute(
        "INSERT INTO search_names (generation_id, doc_id, kind, name,"
        " norm, fold, roman, lang, script, is_preferred, is_short,"
        " is_colloquial)"
        " SELECT %s, %s, k, n, nm, f, r, lg, sc, pref, sh, col"
        " FROM unnest(%s::text[], %s::text[], %s::text[], %s::text[],"
        " %s::text[], %s::text[], %s::text[], %s::boolean[],"
        " %s::boolean[], %s::boolean[])"
        " AS t(k, n, nm, f, r, lg, sc, pref, sh, col)"
        " ON CONFLICT (generation_id, doc_id, kind, norm, lang)"
        " DO NOTHING RETURNING name_id, norm",
        (generation_id, doc_id,
         [nr["kind"] for nr in name_rows],
         [nr["name"] for nr in name_rows],
         [nr["norm"] for nr in name_rows],
         [nr["fold"] for nr in name_rows],
         [nr["roman"] for nr in name_rows],
         [nr["lang"] for nr in name_rows],
         [nr["script"] for nr in name_rows],
         [nr["is_preferred"] for nr in name_rows],
         [nr["is_short"] for nr in name_rows],
         [nr["is_colloquial"] for nr in name_rows])).fetchall()
    return [(pre, str(nid)) for nid, norm in inserted
            for pre in nz.token_prefixes(norm)]


def _flush_pending(conn, generation_id: str,
                   sources: list[tuple[str, str, str]],
                   prefixes: list[tuple[str, str]]) -> None:
    """Write buffered source and prefix rows, one statement per table.

    Must run before every checkpoint commit: a resumed build skips any
    document that already has names, so names committed without their
    sources and prefixes would never be completed."""
    if sources:
        conn.execute(
            "INSERT INTO search_document_sources"
            " (doc_id, source_record_id, dataset_id, role)"
            " SELECT d, s, ds, 'primary'"
            " FROM unnest(%s::uuid[], %s::uuid[], %s::text[]) AS t(d, s, ds)"
            " ON CONFLICT DO NOTHING",
            tuple(list(col) for col in zip(*sources, strict=True)))
        sources.clear()
    if prefixes:
        conn.execute(
            "INSERT INTO search_name_prefixes"
            " (generation_id, prefix, name_id)"
            " SELECT %s, p, n FROM unnest(%s::text[], %s::uuid[]) AS t(p, n)"
            " ON CONFLICT DO NOTHING",
            (generation_id, *(list(col) for col in zip(*prefixes, strict=True))))
        prefixes.clear()


def build_generation(conn, generation_id: str, actor: str) -> dict:
    """Populate a 'building' generation. Idempotent/resumable."""
    from .documents import doc_from_entity
    from .geonames_admin import (
        apply_geonames_admin_names, load_lookups_from_env)
    lookups, lookup_evidence = load_lookups_from_env()
    admin_names_filled = 0
    gen = conn.execute(
        "SELECT status, release_id, scope_countries"
        " FROM search_index_generations"
        " WHERE generation_id=%s", (generation_id,)).fetchone()
    if not gen:
        raise SearchIndexError("generation not found")
    if gen[0] != "building":
        raise SearchIndexError(
            f"generation status {gen[0]} — only 'building' can build")
    release_id = str(gen[1])
    rkey, eids, _ = _release_entity_ids(conn, release_id)
    if gen[2]:
        eids = _filter_by_country(conn, eids, list(gen[2]))

    complete = _named_entity_ids(conn, generation_id)
    skipped = resumed = processed = 0
    sources: list[tuple[str, str, str]] = []
    prefixes: list[tuple[str, str]] = []
    for _eid, ent, assertions, geom, ext, srcs in _entity_rows(
            conn, eids):
        if str(_eid) in complete:
            resumed += 1
            processed += 1
            if processed % BATCH == 0:
                _flush_pending(conn, generation_id, sources, prefixes)
                conn.commit()
            continue
        if ent is None:
            skipped += 1
            continue
        doc = doc_from_entity(ent, assertions, geom, ext, srcs)
        if doc is None:
            skipped += 1
            continue
        before_admin = (doc.get("admin1_name"), doc.get("admin2_name"))
        apply_geonames_admin_names(doc, lookups)
        if (doc.get("admin1_name"), doc.get("admin2_name")) != before_admin:
            admin_names_filled += 1
        doc["wkt"] = geom["wkt"] if geom else None
        doc_id = _insert_doc(conn, generation_id, doc)
        if doc_id is None:
            continue
        sources.extend((doc_id, s["source_record_id"], s["dataset_id"])
                       for s in srcs)
        prefixes.extend(_insert_names(conn, generation_id, doc_id, doc))
        processed += 1
        if processed % BATCH == 0:
            _flush_pending(conn, generation_id, sources, prefixes)
            conn.commit()   # chunked checkpoint — resumable
    _flush_pending(conn, generation_id, sources, prefixes)
    tot_docs, tot_names, tot_prefixes = _generation_row_counts(
        conn, generation_id)
    conn.execute(
        "UPDATE search_index_generations SET doc_count=%s,"
        " name_count=%s, prefix_count=%s, stats = stats || %s"
        " WHERE generation_id=%s",
        (tot_docs, tot_names, tot_prefixes,
         json.dumps({"skipped_no_name_or_geom": skipped,
                     "resumed_existing_docs": resumed,
                     "release_key": rkey,
                     "build_complete": True,
                     "geonames_admin_lookup": lookup_evidence,
                     "admin_names_filled": admin_names_filled}),
         generation_id))
    conn.commit()
    return {"generation_id": generation_id, "docs": tot_docs,
            "names": tot_names, "prefixes": tot_prefixes,
            "skipped": skipped, "resumed": resumed}


def validate_generation(conn, generation_id: str) -> dict:
    """Mandatory gates before activation. Returns {ok, checks}."""
    checks = {}
    g = conn.execute(
        "SELECT status, doc_count, name_count, stats"
        " FROM search_index_generations WHERE generation_id=%s",
        (generation_id,)).fetchone()
    if not g:
        raise SearchIndexError("generation not found")
    checks["build_complete"] = bool(
        (g[3] or {}).get("build_complete"))
    checks["has_docs"] = g[1] > 0
    checks["has_names"] = g[2] > 0
    orphans = conn.execute(
        "SELECT count(*) FROM search_names n LEFT JOIN"
        " search_documents d ON d.doc_id=n.doc_id"
        " WHERE n.generation_id=%s AND d.doc_id IS NULL",
        (generation_id,)).fetchone()[0]
    checks["no_orphan_names"] = orphans == 0
    noname = conn.execute(
        "SELECT count(*) FROM search_documents d WHERE"
        " d.generation_id=%s AND NOT EXISTS (SELECT 1 FROM search_names"
        " n WHERE n.doc_id=d.doc_id)", (generation_id,)).fetchone()[0]
    checks["every_doc_named"] = noname == 0
    unlicensed = conn.execute(
        "SELECT count(*) FROM search_documents WHERE generation_id=%s"
        " AND (licence_domains IS NULL OR cardinality(licence_domains)=0)",
        (generation_id,)).fetchone()[0]
    checks["licence_domains_present"] = unlicensed == 0
    checks["ok"] = all(v for k, v in checks.items() if k != "ok")
    conn.execute(
        "UPDATE search_index_generations SET status=%s, stats ="
        " stats || %s WHERE generation_id=%s",
        ("validating" if checks["ok"] else "failed",
         json.dumps({"validation": checks}), generation_id))
    conn.commit()
    return checks


def activate_generation(conn, generation_id: str, actor: str) -> dict:
    """Atomically activate a validated generation; retire the currently
    active generation OF THE SAME SCOPE. Rollback = call this on a
    retired generation. Refuses activation that would make two active
    generations cover the same country (a 'global' generation overlaps
    everything), which would return duplicate places in federated
    queries."""
    row = conn.execute(
        "SELECT status, scope, scope_countries FROM"
        " search_index_generations WHERE generation_id=%s",
        (generation_id,)).fetchone()
    if not row:
        raise SearchIndexError("generation not found")
    status, scope, countries = row
    if status not in ("validating", "building", "retired"):
        raise SearchIndexError(
            f"cannot activate generation in status {status!r}")
    # re-validate before activation — never trust stale state
    checks = validate_generation(conn, generation_id)
    if not checks["ok"]:
        raise SearchIndexError(f"validation failed: {checks}")
    with conn.transaction():
        # serialise activations so the overlap check cannot race
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('search_gen_activate'))")
        others = conn.execute(
            "SELECT scope, scope_countries FROM search_index_generations"
            " WHERE status='active' AND scope <> %s", (scope,)).fetchall()
        for o_scope, o_countries in others:
            overlap = (countries is None or o_countries is None
                       or set(countries) & set(o_countries))
            if overlap:
                raise SearchIndexError(
                    f"scope {scope!r} overlaps active scope {o_scope!r}"
                    " — retire or narrow it first")
        conn.execute(
            "UPDATE search_index_generations SET status='retired',"
            " retired_at=clock_timestamp() WHERE status='active'"
            " AND scope=%s", (scope,))
        conn.execute(
            "UPDATE search_index_generations SET status='active',"
            " activated_at=clock_timestamp() WHERE generation_id=%s",
            (generation_id,))
    conn.commit()
    return {"generation_id": generation_id, "status": "active",
            "scope": scope, "actor": actor}


def retire_generation(conn, generation_id: str, actor: str,
                      force: bool = False) -> dict:
    """Supported way to take a generation out of service (e.g. retiring a
    'global' generation so regional ones can be activated). Refuses to
    retire the ONLY active generation unless force=True, so search is not
    taken down by accident. Rollback = activate_generation on it again."""
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock("
                     "hashtext('search_gen_activate'))")
        row = conn.execute(
            "SELECT status, scope FROM search_index_generations"
            " WHERE generation_id=%s FOR UPDATE", (generation_id,)
        ).fetchone()
        if not row:
            raise SearchIndexError("generation not found")
        if row[0] != "active":
            raise SearchIndexError(
                f"only an active generation can be retired "
                f"(status {row[0]!r})")
        others = conn.execute(
            "SELECT count(*) FROM search_index_generations WHERE"
            " status='active' AND generation_id <> %s",
            (generation_id,)).fetchone()[0]
        if not others and not force:
            raise SearchIndexError(
                "refusing to retire the only active generation (search "
                "would have no index); activate its replacement first or "
                "pass force")
        conn.execute(
            "UPDATE search_index_generations SET status='retired',"
            " retired_at=clock_timestamp() WHERE generation_id=%s",
            (generation_id,))
    conn.commit()
    return {"generation_id": generation_id, "status": "retired",
            "scope": row[1], "actor": actor, "forced": bool(force),
            "remaining_active": others}


def active_generation(conn, scope: str | None = None):
    """The active generation row. With `scope`, that scope's generation;
    without, the sole active generation (or the 'global' one if several
    regional ones are active, which callers wanting all regions should
    fetch with active_generations())."""
    cols = ("generation_id, release_id, release_manifest_sha256,"
            " search_schema_version, normalization_version,"
            " ranking_version, doc_count, name_count, activated_at")
    if scope:
        return conn.execute(
            f"SELECT {cols} FROM search_index_generations"  # nosec B608  # noqa: S608 — cols is a fixed literal column list
            " WHERE status='active' AND scope=%s", (scope,)).fetchone()
    return conn.execute(
        f"SELECT {cols} FROM search_index_generations WHERE"  # nosec B608  # noqa: S608 — cols is a fixed literal column list
        " status='active' ORDER BY (scope='global') DESC, activated_at"
        " LIMIT 1").fetchone()


def active_generations(conn) -> list[dict]:
    """All active generations (one per scope) with scope metadata."""
    return [dict(zip(
        ("generation_id", "scope", "scope_countries", "release_id",
         "doc_count", "name_count", "activated_at"), r, strict=False))
        for r in conn.execute(
            "SELECT generation_id::text, scope, scope_countries,"
            " release_id::text, doc_count, name_count, activated_at"
            " FROM search_index_generations WHERE status='active'"
            " ORDER BY scope").fetchall()]


def list_generations(conn, limit: int = 50):
    return [dict(zip(
        ("generation_id", "release_id", "manifest_sha256",
         "schema_version", "norm_version", "rank_version", "doc_count",
         "name_count", "status", "created_at", "activated_at", "scope",
         "scope_countries"),
        r, strict=False)) for r in conn.execute(
        "SELECT g.generation_id, g.release_id,"
        " g.release_manifest_sha256, g.search_schema_version,"
        " g.normalization_version, g.ranking_version, g.doc_count,"
        " g.name_count, g.status, g.created_at, g.activated_at,"
        " g.scope, g.scope_countries"
        " FROM search_index_generations g"
        " ORDER BY g.created_at DESC LIMIT %s", (limit,)).fetchall()]
