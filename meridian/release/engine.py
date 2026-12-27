"""Reproducible publication and release system (M3/GEO-0005, Workstream G).

Builds immutable, content-addressed releases from canonical state:
manifest captures scope, entity/representation versions, source records
and snapshots, adapter/mapping/policy/quality versions, provenance,
licence-domain composition, export formats and artifact checksums.

Hard gates (fail closed):
  - any 'unclassified' or unknown licence domain in scope
  - OSM-domain data mixed into non-OSM releases (isolation, ADR-0008)
  - 'restricted' domain without explicit allow_restricted flag
  - quarantined/failed quality records referenced by the release
  - missing provenance (entity without any provenance link)

Activation is policy-controlled: ReleaseService.activate() validates
gates, flips status, and appends to release_activations. Rollback is a
new activation event referencing the previous release — old releases
are never rewritten.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, UTC
from pathlib import Path

from psycopg.types.json import Jsonb

from ..canonical import ids
from ..canonical.policy import POLICY_VERSION
from ..quality.engine import RULES_VERSION
from ..match.engine import MATCHER_VERSION
from ..extract.mapping import MAPPING_SCHEMA_VERSION
from ..storage import LocalStore, ObjectStore, content_key, open_store, read_ref

RELEASE_SCHEMA_VERSION = "1.0"

# ---- compact DB manifest (GEO-0011 scale fix) ------------------------
# The full manifest (per-entity assertions, provenance, source records)
# is always written as the content-addressed `manifest` artifact. It was
# ALSO stored inline in releases.manifest (jsonb), which Postgres caps at
# 256 MiB: a 114,631-entity release with alt-name assertions failed with
# "total size of jsonb object elements exceeds the maximum of 268435455
# bytes". Above the threshold the DB row keeps a COMPACT manifest holding
# everything the DB-side readers use (entity ids, geometry-version
# selection fields, licence, versions, exports) plus a verifiable
# reference to the full artifact. Below it nothing changes.
INLINE_MANIFEST_MAX_DEFAULT = 64 * 1024 * 1024
JSONB_HARD_CAP = 200 * 1024 * 1024   # headroom under PG's 268,435,455
# Above this many entities a geojson-only build does not retain assertion
# values or WKB for the whole scope. Parquet and GeoPackage still need a
# table in memory, so they are refused at this size rather than attempted.
FULL_STATE_ENTITIES_DEFAULT = 2000
_RELEASE_BATCH = 256


def _full_state_limit() -> int:
    try:
        return int(os.environ.get("MERIDIAN_RELEASE_FULL_STATE_MAX",
                                  FULL_STATE_ENTITIES_DEFAULT))
    except ValueError:
        return FULL_STATE_ENTITIES_DEFAULT


def _inline_manifest_max() -> int:
    try:
        return int(os.environ.get("MERIDIAN_RELEASE_INLINE_MANIFEST_MAX",
                                  INLINE_MANIFEST_MAX_DEFAULT))
    except ValueError:
        return INLINE_MANIFEST_MAX_DEFAULT


def compact_manifest(manifest: dict, locator: str, sha256: str,
                     size_bytes: int) -> dict:
    """DB-resident manifest for large releases. Keeps exactly the fields
    read by search (canonical_state keys), the tile server (geometry
    version selection), the licence gates and the catalogue; bulk
    per-entity detail lives only in the referenced artifact."""
    keep_geom = ("geometry_version_id", "geom_type", "validity",
                 "valid_from", "valid_to")
    state = manifest.get("canonical_state") or {}
    out = {k: v for k, v in manifest.items()
           if k not in ("canonical_state", "provenance", "source_records")}
    out["canonical_state"] = {
        eid: {"assertions": len(st.get("assertions", [])),
              "geometry_versions": [
                  {k: g.get(k) for k in keep_geom}
                  for g in st.get("geometry_versions", [])]}
        for eid, st in state.items()}
    out["provenance"] = {}
    out["source_records"] = {}
    out["manifest_storage"] = {
        "mode": "artifact", "locator": locator, "sha256": sha256,
        "size_bytes": size_bytes,
        "provenance_entities": len(manifest.get("provenance") or {}),
        "source_record_entities": len(manifest.get("source_records") or {}),
        "note": "full manifest (assertions, provenance, source records) "
                "is the content-addressed artifact at `locator`"}
    return out


_ALLOWED_DOMAINS = {"open", "sharealike", "osm", "restricted",
                    "original", "unclassified"}


def write_feature_collection(path, features) -> int:
    """Write a canonical FeatureCollection without holding its JSON text.

    Byte-compatible with ``_canonical_json`` of the same document: keys
    are sorted, so the file is ``{"features":[...],"type":"FeatureCollection"}``.
    Returns the feature count.
    """
    n = 0
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('{"features":[')
        first = True
        for feat in features:
            if not first:
                fh.write(",")
            first = False
            fh.write(_canonical_json(feat).decode("utf-8"))
            n += 1
        fh.write('],"type":"FeatureCollection"}')
    return n


def _canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      default=str).encode("utf-8")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class ReleaseError(Exception):
    pass


class ReleaseService:
    def __init__(self, conn, actor: str = "meridian/release",
                 store: ObjectStore | None = None):
        self.conn = conn
        self.actor = actor
        self._store = store  # None -> resolved per build() call

    # ---------------- scope gathering ----------------

    def _scope_entities(self, scope: dict) -> list[dict]:
        """Active entities in scope, deterministically ordered."""
        eclass = scope.get("entity_class")
        where = "e.lifecycle_status='active'"
        params: list = []
        if eclass:
            where += " AND e.entity_class=%s"
            params.append(eclass)
        rows = self.conn.execute(
            f"SELECT e.entity_id, e.entity_class, e.licence_domains, e.public_id"  # nosec B608  # noqa: S608 — where clause is internal literals; values bound via %s
            f" FROM entities e WHERE {where} ORDER BY e.entity_id",
            params).fetchall()
        return [{"entity_id": str(r[0]), "entity_class": r[1],
                 "licence_domains": list(r[2] or []), "public_id": r[3]}
                for r in rows]

    def _entity_canonical_state(self, entity_ids: list[str]) -> dict:
        """Current assertions + current geometry versions per entity."""
        out: dict = {e: {"assertions": [], "geometry_versions": []}
               for e in entity_ids}
        if not entity_ids:
            return out
        for r in self.conn.execute(
                "SELECT assertion_id, subject_id, predicate, value,"
                " licence_domains, recorded_at FROM assertions"
                " WHERE subject_type='entity' AND status='current'"
                "   AND superseded_at IS NULL"
                "   AND subject_id = ANY(%s) ORDER BY assertion_id",
                (entity_ids,)).fetchall():
            out[str(r[1])]["assertions"].append({
                "assertion_id": str(r[0]), "predicate": r[2],
                "value": r[3], "licence_domains": list(r[4] or []),
                "recorded_at": r[5].isoformat() if r[5] else None})
        for r in self.conn.execute(
                "SELECT geometry_version_id, entity_id, geom_type, validity,"
                " crs_status, source_crs, axis_order, licence_domains,"
                " valid_from, valid_to, ST_AsEWKB(geom) AS wkb"
                " FROM geometry_versions"
                " WHERE superseded_at IS NULL AND entity_id = ANY(%s::uuid[])"
                " ORDER BY geometry_version_id", (entity_ids,)).fetchall():
            out[str(r[1])]["geometry_versions"].append({
                "geometry_version_id": str(r[0]), "geom_type": r[2],
                "validity": r[3], "crs_status": r[4], "source_crs": r[5],
                "axis_order": r[6], "licence_domains": list(r[7] or []),
                "valid_from": r[8].isoformat() if r[8] else None,
                "valid_to": r[9].isoformat() if r[9] else None,
                "wkb_sha256": _sha(bytes(r[10])) if r[10] else None})
        return out

    def _entity_provenance(self, entity_ids: list[str]) -> dict:
        rows = self.conn.execute(
            "SELECT from_type, from_id, to_type, to_id, relation"
            " FROM provenance_links WHERE to_type='entity'"
            "   AND to_id = ANY(%s::uuid[]) ORDER BY link_id",
            (entity_ids,)).fetchall()
        out: dict[str, list] = {}
        for ft, fid, _tt, tid, rel in rows:
            out.setdefault(str(tid), []).append(
                {"from": f"{ft}:{fid}", "relation": rel})
        return out

    def _entity_source_records(self, entity_ids: list[str]) -> dict:
        """Source records that produced each entity (via provenance)."""
        rows = self.conn.execute(
            "SELECT pl.to_id, sr.source_record_id, sr.dataset_id,"
            " sr.snapshot_sha256, sr.source_native_id, sr.adapter,"
            " sr.adapter_version, sr.licence_domain, er.adapter,"
            " er.adapter_version, er.schema_map_version"
            " FROM provenance_links pl"
            " JOIN source_records sr ON sr.source_record_id = pl.from_id"
            "   AND pl.from_type='source_record'"
            " LEFT JOIN extraction_runs er ON er.run_id = sr.run_id"
            " WHERE pl.to_type='entity' AND pl.relation='derived_from'"
            "   AND pl.to_id = ANY(%s::uuid[]) ORDER BY sr.source_record_id",
            (entity_ids,)).fetchall()
        out: dict[str, list] = {}
        for r in rows:
            out.setdefault(str(r[0]), []).append({
                "source_record_id": str(r[1]), "dataset_id": r[2],
                "snapshot_sha256": r[3], "source_native_id": r[4],
                "adapter": r[8] or r[5], "adapter_version": r[9] or r[6],
                "schema_map_version": r[10], "licence_domain": r[7]})
        return out

    # ---------------- gates ----------------

    def _check_gates(self, entities: list[dict], state: dict,
                     prov: dict, srcs: dict,
                     allow_restricted: bool) -> list[str]:
        errs = []
        all_domains = set()
        for e in entities:
            all_domains.update(e["licence_domains"])
        # child-level domains must not smuggle restricted lineage into an
        # 'open' entity (review 3, finding 3)
        for _eid, st in state.items():
            for a in st["assertions"]:
                all_domains.update(a.get("licence_domains") or [])
            for g in st["geometry_versions"]:
                all_domains.update(g.get("licence_domains") or [])
        for v in srcs.values():
            for s in v:
                if s.get("licence_domain"):
                    all_domains.add(s["licence_domain"])
        for d in sorted(all_domains):
            if d not in _ALLOWED_DOMAINS:
                errs.append(f"unknown licence_domain {d!r} in scope")
            if d == "unclassified":
                errs.append("unclassified licence domain in release scope")
            if d == "restricted" and not allow_restricted:
                errs.append("restricted domain requires allow_restricted")
        # OSM isolation: osm-domain entities cannot share a release with
        # non-osm domains unless the release is osm-only (ADR-0008)
        has_osm = "osm" in all_domains
        has_non_osm = bool(all_domains - {"osm"})
        if has_osm and has_non_osm:
            errs.append("OSM-derived data cannot mix with other licence "
                        "domains in one release (ADR-0008 isolation)")
        # provenance completeness: every entity needs lineage to at least
        # one source_record — proposal-only links are not publication
        # provenance (review 3, finding 5)
        for e in entities:
            eid = e["entity_id"]
            has_sr = any(link["relation"] == "derived_from"
                         and link["from"].startswith("source_record:")
                         for link in prov.get(eid, []))
            if not has_sr and not srcs.get(eid):
                errs.append(f"entity {eid} has no source-record lineage")
        # quality gate: source records in scope with fail/quarantined
        # assessments must not ship (review 3, finding 3)
        sr_ids = [s["source_record_id"] for v in srcs.values() for s in v]
        if sr_ids:
            bad_q = self.conn.execute(
                "SELECT count(*) FROM quality_assessments"
                " WHERE subject_type='source_record'"
                "   AND subject_id = ANY(%s)"
                "   AND result IN ('fail','quarantined')",
                (sr_ids,)).fetchone()[0]
            if bad_q:
                errs.append(f"{bad_q} quality assessment(s) failed/"
                            "quarantined on in-scope source records")
        # quality gate: entities whose source records failed mandatory
        # quality checks are excluded upstream; here we verify no
        # 'quarantined' geometry versions are current
        for e in entities:
            for g in state[e["entity_id"]]["geometry_versions"]:
                if g["validity"] == "invalid_quarantined" \
                        or g["crs_status"] == "quarantined":
                    errs.append(
                        f"entity {e['entity_id']} has quarantined geometry "
                        f"{g['geometry_version_id']}")
        return errs

    def _check_gates_sql(self, entity_ids: list[str],
                         allow_restricted: bool) -> list[str]:
        """Same release gates as ``_check_gates``, evaluated in the database.

        The result does not depend on loading assertion values or geometry
        bytes. Error text matches the in-memory gate so callers see the
        same failures.
        """
        if not entity_ids:
            return []
        errs: list[str] = []
        # assertions.subject_id is text; entity and provenance ids are uuid.
        rows = self.conn.execute(
            "SELECT DISTINCT d FROM ("
            " SELECT unnest(COALESCE(licence_domains,'{}')) AS d"
            "   FROM entities WHERE entity_id = ANY(%s::uuid[])"
            " UNION SELECT unnest(COALESCE(licence_domains,'{}'))"
            "   FROM assertions WHERE subject_type='entity'"
            "    AND status='current' AND superseded_at IS NULL"
            "    AND subject_id = ANY(%s::text[])"
            " UNION SELECT unnest(COALESCE(licence_domains,'{}'))"
            "   FROM geometry_versions WHERE superseded_at IS NULL"
            "    AND entity_id = ANY(%s::uuid[])"
            " UNION SELECT sr.licence_domain"
            "   FROM provenance_links pl"
            "   JOIN source_records sr ON sr.source_record_id = pl.from_id"
            "  WHERE pl.from_type='source_record' AND pl.to_type='entity'"
            "    AND pl.relation='derived_from'"
            "    AND pl.to_id = ANY(%s::uuid[])"
            "    AND sr.licence_domain IS NOT NULL"
            ") u WHERE d IS NOT NULL AND d <> ''",
            (entity_ids, entity_ids, entity_ids, entity_ids)).fetchall()
        all_domains = {r[0] for r in rows}
        for d in sorted(all_domains):
            if d not in _ALLOWED_DOMAINS:
                errs.append(f"unknown licence_domain {d!r} in scope")
            if d == "unclassified":
                errs.append("unclassified licence domain in release scope")
            if d == "restricted" and not allow_restricted:
                errs.append("restricted domain requires allow_restricted")
        if "osm" in all_domains and all_domains - {"osm"}:
            errs.append("OSM-derived data cannot mix with other licence "
                        "domains in one release (ADR-0008 isolation)")
        missing = self.conn.execute(
            "SELECT e.entity_id::text FROM entities e"
            " WHERE e.entity_id = ANY(%s::uuid[])"
            "   AND NOT EXISTS ("
            "     SELECT 1 FROM provenance_links pl"
            "      WHERE pl.to_type='entity' AND pl.to_id=e.entity_id"
            "        AND pl.relation='derived_from'"
            "        AND pl.from_type='source_record')"
            " ORDER BY 1", (entity_ids,)).fetchall()
        for (eid,) in missing:
            errs.append(f"entity {eid} has no source-record lineage")
        bad_q = self.conn.execute(
            "SELECT count(*) FROM quality_assessments"
            " WHERE subject_type='source_record'"
            "   AND result IN ('fail','quarantined')"
            "   AND subject_id IN ("
            "     SELECT pl.from_id::text FROM provenance_links pl"
            "      WHERE pl.from_type='source_record'"
            "        AND pl.to_type='entity'"
            "        AND pl.relation='derived_from'"
            "        AND pl.to_id = ANY(%s::uuid[]))",
            (entity_ids,)).fetchone()[0]
        if bad_q:
            errs.append(f"{bad_q} quality assessment(s) failed/"
                        "quarantined on in-scope source records")
        quarantined = self.conn.execute(
            "SELECT entity_id::text, geometry_version_id::text"
            " FROM geometry_versions"
            " WHERE superseded_at IS NULL"
            "   AND entity_id = ANY(%s::uuid[])"
            "   AND (validity='invalid_quarantined'"
            "        OR crs_status='quarantined')"
            " ORDER BY 1, 2", (entity_ids,)).fetchall()
        for eid, gvid in quarantined:
            errs.append(f"entity {eid} has quarantined geometry {gvid}")
        return errs

    # ---------------- build ----------------

    def _store_for(self, out_dir, store) -> ObjectStore:
        """Resolve the artifact store: explicit arg > service default >
        out_dir as a local store (back-compat) > env/default store."""
        if store is not None:
            return store
        if self._store is not None:
            return self._store
        if out_dir is not None:
            return LocalStore(out_dir)
        return open_store()

    def build(self, scope: dict, out_dir: str | Path | None = None,
              formats: list[str] | None = None,
              allow_restricted: bool = False,
              release_key: str | None = None,
              store: ObjectStore | None = None) -> dict:
        """Build a release: manifest + exported artifacts in object store.

        scope: {"entity_class": optional, "dataset_ids": optional}
        formats: subset of {"geojson","geoparquet","gpkg"}
        out_dir: legacy convenience — treated as a LocalStore root when
            no explicit store is given (keeps M3 call sites working).
        Returns {release_id, release_key, manifest_sha256, artifacts}.
        """
        formats = formats or ["geojson"]
        store = self._store_for(out_dir, store)
        rkey = release_key or self._next_key()

        entities = self._scope_entities(scope)
        if not entities:
            raise ReleaseError("release scope contains no active entities")
        eids = [e["entity_id"] for e in entities]
        # Gates run in SQL before any assertion or geometry payload is
        # loaded, so a rejected release does not retain the scope.
        gate_errs = self._check_gates_sql(eids, allow_restricted)
        if gate_errs:
            raise ReleaseError("release gates failed: " + "; ".join(gate_errs))
        if (len(entities) > _full_state_limit()
                and formats != ["geojson"]):
            raise ReleaseError(
                "geoparquet and geopackage materialise a table in memory; "
                f"a scope of {len(entities)} entities exceeds "
                f"{_full_state_limit()}. Export geojson, or narrow the scope.")
        if len(entities) > _full_state_limit():
            return self._build_bounded(entities, scope, formats, rkey, store)
        state = self._entity_canonical_state(eids)
        prov = self._entity_provenance(eids)
        srcs = self._entity_source_records(eids)

        # licence composition
        domains = sorted({d for e in entities for d in e["licence_domains"]})
        src_domains = sorted({s["licence_domain"]
                              for v in srcs.values() for s in v
                              if s.get("licence_domain")})

        # versions in scope
        adapter_versions = sorted({s["adapter_version"]
                                   for v in srcs.values() for s in v
                                   if s.get("adapter_version")})
        map_versions = sorted({s["schema_map_version"]
                               for v in srcs.values() for s in v
                               if s.get("schema_map_version")})

        # export artifacts (deterministic order) — content-addressed
        # keys under releases/<key>/ in the configured object store
        artifacts = []
        feature_count = 0
        # GeoJSON is streamed to disk so the export text is not a second
        # full copy of the feature list. Parquet and GeoPackage still
        # materialise their tables; they are opt-in formats.
        geojson_only = formats == ["geojson"]
        features = None if geojson_only else self._features(entities, state)
        for fmt in formats:
            if fmt == "geojson":
                import os
                import tempfile
                fd, tmp = tempfile.mkstemp(prefix="mr-rel-", suffix=".geojson")
                os.close(fd)
                try:
                    src = self._iter_features(entities, state) if features is None else features
                    feature_count = write_feature_collection(tmp, src)
                    ref = store.put_file(
                        f"releases/{rkey}", tmp, ext="geojson",
                        content_type="application/geo+json")
                finally:
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
                artifacts.append({
                    "kind": "geojson", "locator": str(ref),
                    "sha256": ref.sha256, "size_bytes": ref.size_bytes,
                    "record_count": feature_count})
            elif fmt == "geoparquet":
                assert features is not None
                data = self._export_parquet(features)
                artifacts.append(self._write_artifact(
                    store, rkey, "geoparquet", "parquet", data,
                    len(features)))
                feature_count = len(features)
            elif fmt == "gpkg":
                assert features is not None
                data = self._export_gpkg(features)
                artifacts.append(self._write_artifact(
                    store, rkey, "gpkg", "gpkg", data, len(features)))
                feature_count = len(features)
            else:
                raise ReleaseError(f"unknown export format {fmt!r}")

        manifest = {
            "schema_version": RELEASE_SCHEMA_VERSION,
            "release_key": rkey,
            "scope": scope,
            "feature_count": feature_count,
            "entities": [{"entity_id": e["entity_id"],
                          "entity_class": e["entity_class"],
                          "public_id": e["public_id"],
                          "licence_domains": e["licence_domains"],
                          "assertions": len(state[e["entity_id"]]["assertions"]),
                          "geometry_versions":
                              len(state[e["entity_id"]]["geometry_versions"])}
                         for e in entities],
            "canonical_state": state,
            "provenance": prov,
            "source_records": srcs,
            "versions": {
                "policy": POLICY_VERSION,
                "quality_rules": RULES_VERSION,
                "matcher": MATCHER_VERSION,
                "mapping_schema": MAPPING_SCHEMA_VERSION,
                "adapter_versions": adapter_versions,
                "schema_map_versions": map_versions,
            },
            "licence": {
                "entity_domains": domains,
                "source_record_domains": src_domains,
                "attribution": "See per-source records; licence domains "
                               "preserved per entity/assertion/geometry.",
                "restrictions": sorted(d for d in domains
                                       if d == "restricted"),
            },
            "exports": [{"kind": a["kind"], "locator": a["locator"],
                         "sha256": a["sha256"], "size_bytes": a["size_bytes"],
                         "record_count": a["record_count"]}
                        for a in artifacts],
            "build": {
                "built_at": datetime.now(UTC).isoformat(),
                "builder": self.actor,
                "reproducibility": "canonical JSON (sorted keys), "
                                   "deterministic entity ordering by id; "
                                   "artifact sha256 verified post-write",
            },
        }
        # manifest artifact itself — content-addressed in the same store
        manifest_bytes = _canonical_json(manifest)
        manifest_sha = _sha(manifest_bytes)
        mref = store.put(content_key("manifests", manifest_bytes, "json"),
                         manifest_bytes, content_type="application/json")
        mlocator = str(mref)

        # verify artifact checksums independently (store read-back)
        for a in artifacts:
            if _sha(read_ref(str(a["locator"]))) != a["sha256"]:
                raise ReleaseError(
                    f"artifact checksum mismatch for {a['locator']}")

        # persist release + artifacts (built status)
        db_manifest = manifest
        if len(manifest_bytes) > _inline_manifest_max():
            db_manifest = compact_manifest(manifest, mlocator, manifest_sha,
                                           len(manifest_bytes))
        approx = len(json.dumps(db_manifest, separators=(",", ":"),
                                default=str))
        if approx > JSONB_HARD_CAP:
            raise ReleaseError(
                f"release manifest ({approx} bytes even compacted) exceeds "
                "what one jsonb row can hold; partition the release by "
                "scope/region")
        rid = str(ids.uuid7())
        version = self._next_version()
        self.conn.execute(
            "INSERT INTO releases (release_id, release_key, version, status,"
            " scope, manifest, manifest_sha256, licence_domains,"
            " policy_version, quality_profile)"
            " VALUES (%s,%s,%s,'built',%s,%s,%s,%s,%s,%s)",
            (rid, rkey, version, Jsonb(scope), Jsonb(db_manifest),
             manifest_sha, domains, POLICY_VERSION,
             scope.get("quality_profile")))
        for a in artifacts:
            self.conn.execute(
                "INSERT INTO release_artifacts (release_id, kind, locator,"
                " sha256, size_bytes, record_count)"
                " VALUES (%s,%s,%s,%s,%s,%s)",
                (rid, a["kind"], a["locator"], a["sha256"], a["size_bytes"],
                 a["record_count"]))
        # manifest artifact itself (already stored content-addressed)
        self.conn.execute(
            "INSERT INTO release_artifacts (release_id, kind, locator, sha256,"
            " size_bytes, record_count) VALUES (%s,'manifest',%s,%s,%s,%s)",
            (rid, mlocator, manifest_sha, len(manifest_bytes),
             len(entities)))
        return {"release_id": rid, "release_key": rkey, "version": version,
                "manifest_sha256": manifest_sha, "artifacts": artifacts,
                "feature_count": feature_count, "licence_domains": domains}

    def _build_bounded(self, entities, scope, formats, rkey, store) -> dict:
        """GeoJSON release that never holds the whole scope's payloads.

        The manifest keeps geometry-version selection fields and assertion
        counts. Assertion values are written into the GeoJSON from one
        batch at a time and then dropped. Parquet and GeoPackage are not
        produced on this path.
        """
        eids = [e["entity_id"] for e in entities]
        domains = sorted({d for e in entities for d in e["licence_domains"]})
        src_domains = sorted(r[0] for r in self.conn.execute(
            "SELECT DISTINCT sr.licence_domain FROM provenance_links pl"
            " JOIN source_records sr ON sr.source_record_id = pl.from_id"
            " WHERE pl.from_type='source_record' AND pl.to_type='entity'"
            "   AND pl.relation='derived_from'"
            "   AND pl.to_id = ANY(%s::uuid[])"
            "   AND sr.licence_domain IS NOT NULL", (eids,)).fetchall())
        adapter_versions = sorted(r[0] for r in self.conn.execute(
            "SELECT DISTINCT COALESCE(er.adapter_version, sr.adapter_version)"
            " FROM provenance_links pl"
            " JOIN source_records sr ON sr.source_record_id = pl.from_id"
            " LEFT JOIN extraction_runs er ON er.run_id = sr.run_id"
            " WHERE pl.from_type='source_record' AND pl.to_type='entity'"
            "   AND pl.relation='derived_from'"
            "   AND pl.to_id = ANY(%s::uuid[])"
            "   AND COALESCE(er.adapter_version, sr.adapter_version)"
            "       IS NOT NULL", (eids,)).fetchall())
        map_versions = sorted(r[0] for r in self.conn.execute(
            "SELECT DISTINCT er.schema_map_version FROM provenance_links pl"
            " JOIN source_records sr ON sr.source_record_id = pl.from_id"
            " JOIN extraction_runs er ON er.run_id = sr.run_id"
            " WHERE pl.from_type='source_record' AND pl.to_type='entity'"
            "   AND pl.relation='derived_from'"
            "   AND pl.to_id = ANY(%s::uuid[])"
            "   AND er.schema_map_version IS NOT NULL",
            (eids,)).fetchall())
        compact: dict = {}
        summaries: list = []

        def features():
            for i in range(0, len(entities), _RELEASE_BATCH):
                chunk = entities[i:i + _RELEASE_BATCH]
                ids = [e["entity_id"] for e in chunk]
                state = self._entity_canonical_state(ids)
                for e in chunk:
                    st = state[e["entity_id"]]
                    compact[e["entity_id"]] = {
                        "assertions": len(st["assertions"]),
                        "geometry_versions": [
                            {"geometry_version_id": g["geometry_version_id"],
                             "geom_type": g["geom_type"],
                             "validity": g["validity"],
                             "valid_from": g["valid_from"],
                             "valid_to": g["valid_to"]}
                            for g in st["geometry_versions"]],
                    }
                    summaries.append({
                        "entity_id": e["entity_id"],
                        "entity_class": e["entity_class"],
                        "public_id": e["public_id"],
                        "licence_domains": e["licence_domains"],
                        "assertions": len(st["assertions"]),
                        "geometry_versions": len(st["geometry_versions"]),
                    })
                yield from self._iter_features(chunk, state)

        import os
        import tempfile
        artifacts = []
        fd, tmp = tempfile.mkstemp(prefix="mr-rel-", suffix=".geojson")
        os.close(fd)
        try:
            feature_count = write_feature_collection(tmp, features())
            ref = store.put_file(
                f"releases/{rkey}", tmp, ext="geojson",
                content_type="application/geo+json")
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        artifacts.append({
            "kind": "geojson", "locator": str(ref),
            "sha256": ref.sha256, "size_bytes": ref.size_bytes,
            "record_count": feature_count})
        manifest = {
            "schema_version": RELEASE_SCHEMA_VERSION,
            "release_key": rkey,
            "scope": scope,
            "feature_count": feature_count,
            "entities": summaries,
            "canonical_state": compact,
            "provenance": {},
            "source_records": {},
            "state_retention": {
                "mode": "batched",
                "batch_entities": _RELEASE_BATCH,
                "note": "assertion values are in the GeoJSON and the "
                        "assertions table; this manifest keeps selection "
                        "fields and counts only",
            },
            "versions": {
                "policy": POLICY_VERSION,
                "quality_rules": RULES_VERSION,
                "matcher": MATCHER_VERSION,
                "mapping_schema": MAPPING_SCHEMA_VERSION,
                "adapter_versions": adapter_versions,
                "schema_map_versions": map_versions,
            },
            "licence": {
                "entity_domains": domains,
                "source_record_domains": src_domains,
                "attribution": "See per-source records; licence domains "
                               "preserved per entity/assertion/geometry.",
                "restrictions": sorted(d for d in domains
                                       if d == "restricted"),
            },
            "exports": [{"kind": a["kind"], "locator": a["locator"],
                         "sha256": a["sha256"], "size_bytes": a["size_bytes"],
                         "record_count": a["record_count"]}
                        for a in artifacts],
            "build": {
                "built_at": datetime.now(UTC).isoformat(),
                "builder": self.actor,
                "reproducibility": "canonical JSON (sorted keys), "
                                   "deterministic entity ordering by id; "
                                   "artifact sha256 verified post-write",
            },
        }
        manifest_bytes = _canonical_json(manifest)
        manifest_sha = _sha(manifest_bytes)
        mref = store.put(content_key("manifests", manifest_bytes, "json"),
                         manifest_bytes, content_type="application/json")
        mlocator = str(mref)
        for a in artifacts:
            if _sha(read_ref(str(a["locator"]))) != a["sha256"]:
                raise ReleaseError(
                    f"artifact checksum mismatch for {a['locator']}")
        rid = str(ids.uuid7())
        version = self._next_version()
        self.conn.execute(
            "INSERT INTO releases (release_id, release_key, version, status,"
            " scope, manifest, manifest_sha256, licence_domains,"
            " policy_version, quality_profile)"
            " VALUES (%s,%s,%s,'built',%s,%s,%s,%s,%s,%s)",
            (rid, rkey, version, Jsonb(scope), Jsonb(manifest),
             manifest_sha, domains, POLICY_VERSION,
             scope.get("quality_profile")))
        for a in artifacts:
            self.conn.execute(
                "INSERT INTO release_artifacts (release_id, kind, locator,"
                " sha256, size_bytes, record_count)"
                " VALUES (%s,%s,%s,%s,%s,%s)",
                (rid, a["kind"], a["locator"], a["sha256"], a["size_bytes"],
                 a["record_count"]))
        self.conn.execute(
            "INSERT INTO release_artifacts (release_id, kind, locator, sha256,"
            " size_bytes, record_count) VALUES (%s,'manifest',%s,%s,%s,%s)",
            (rid, mlocator, manifest_sha, len(manifest_bytes),
             len(entities)))
        return {"release_id": rid, "release_key": rkey, "version": version,
                "manifest_sha256": manifest_sha, "artifacts": artifacts,
                "feature_count": feature_count, "licence_domains": domains}

    # ---------------- export helpers ----------------

    def _features(self, entities, state) -> list[dict]:
        return list(self._iter_features(entities, state))

    def _choose_geometry(self, geometry_versions: list[dict]) -> dict | None:
        today = date.today().isoformat()
        # pick the valid geometry version covering 'now' (review 2,
        # finding 6): valid_from <= today < valid_to, falling back to
        # the newest 'valid' row when no window covers today
        candidates = [g for g in geometry_versions
                      if g["validity"] == "valid"]
        chosen = None
        for g in sorted(candidates, key=lambda x: x["valid_from"]
                        or "", reverse=True):
            vf, vt = g["valid_from"], g["valid_to"]
            if (vf is None or vf <= today) and (vt is None or vt > today):
                chosen = g
                break
        if chosen is None and candidates:
            chosen = max(candidates, key=lambda x: x["valid_from"] or "")
        return chosen

    def _iter_features(self, entities, state):
        chosen_ids = []
        chosen_by_entity: dict[str, str] = {}
        for e in entities:
            chosen = self._choose_geometry(
                state[e["entity_id"]]["geometry_versions"])
            if chosen is not None:
                gvid = chosen["geometry_version_id"]
                chosen_by_entity[e["entity_id"]] = gvid
                chosen_ids.append(gvid)
        geoms = self._geom_geojson_many(chosen_ids)
        for e in entities:
            eid = e["entity_id"]
            st = state[eid]
            props = {"entity_id": eid, "entity_class": e["entity_class"],
                     "public_id": e["public_id"],
                     "licence_domains": e["licence_domains"]}
            for a in st["assertions"]:
                props[f"attr:{a['predicate']}"] = a["value"]
            gvid = chosen_by_entity.get(eid)
            geom = geoms.get(gvid) if gvid else None
            yield {"type": "Feature", "geometry": geom, "properties": props}

    def _geom_geojson_many(self, gvids: list[str]) -> dict:
        if not gvids:
            return {}
        rows = self.conn.execute(
            "SELECT geometry_version_id, ST_AsGeoJSON(geom)::json"
            " FROM geometry_versions"
            " WHERE geometry_version_id = ANY(%s::uuid[])",
            (gvids,)).fetchall()
        return {str(r[0]): r[1] for r in rows}

    def _geom_geojson(self, entity_id: str, gvid: str):
        return self._geom_geojson_many([gvid]).get(gvid)

    def _write_artifact(self, store: ObjectStore, rkey: str, kind: str,
                        ext: str, data: bytes, count: int) -> dict:
        # content-addressed key + store ref — no absolute local paths
        key = f"releases/{rkey}/{kind}-{content_key(kind, data, ext).split('/')[-1]}"
        ref = store.put(key, data)
        return {"kind": kind, "locator": str(ref), "sha256": ref.sha256,
                "size_bytes": ref.size_bytes, "record_count": count}

    def _export_parquet(self, features) -> bytes:
        """GeoParquet 1.0.0: WKB 'geometry' column + geo metadata so the
        file round-trips through our own extract_geoparquet adapter."""
        import io
        import pyarrow as pa
        rows = []
        geom_types = set()
        for f in features:
            props = dict(f["properties"])
            geom = f.get("geometry")
            wkb = None
            if geom:
                from shapely import wkb as shapely_wkb
                from shapely.geometry import shape as shp_shape
                wkb = shapely_wkb.dumps(shp_shape(geom))
                gt = geom.get("type")
                if gt:
                    geom_types.add(gt)
            rows.append({
                "entity_id": props.pop("entity_id"),
                "entity_class": props.pop("entity_class"),
                "public_id": props.pop("public_id"),
                "licence_domains": ",".join(props.pop("licence_domains")),
                "geometry": wkb,
                "attributes": json.dumps(props, sort_keys=True,
                                         default=str),
            })
        table = pa.Table.from_pylist(rows)
        geo_meta = {
            "version": "1.0.0",
            "primary_column": "geometry",
            "columns": {"geometry": {
                "encoding": "WKB",
                "crs": "OGC:CRS84",
                "geometry_types": sorted(geom_types) or ["Geometry"],
            }},
        }
        import pyarrow.parquet as _pq
        schema = table.schema.with_metadata({
            b"geo": json.dumps(geo_meta).encode("utf-8")})
        buf = io.BytesIO()
        _pq.write_table(table.cast(schema), buf)
        return buf.getvalue()

    def _export_gpkg(self, features) -> bytes:
        """Minimal valid GeoPackage with one 'features' layer."""
        import sqlite3
        import tempfile
        from shapely import wkb as shapely_wkb
        from shapely.geometry import shape as shp_shape

        fd, tmp = tempfile.mkstemp(suffix=".gpkg")
        import os
        os.close(fd)
        try:
            conn = sqlite3.connect(tmp)
            conn.executescript("""
            CREATE TABLE gpkg_spatial_ref_sys (
              srs_name TEXT NOT NULL, srs_id INTEGER NOT NULL PRIMARY KEY,
              organization TEXT NOT NULL, organization_coordsys_id INTEGER NOT NULL,
              definition TEXT NOT NULL, description TEXT);
            CREATE TABLE gpkg_contents (
              table_name TEXT NOT NULL PRIMARY KEY, data_type TEXT NOT NULL,
              identifier TEXT UNIQUE, description TEXT DEFAULT '',
              last_change TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              min_x REAL, min_y REAL, max_x REAL, max_y REAL, srs_id INTEGER);
            CREATE TABLE gpkg_geometry_columns (
              table_name TEXT NOT NULL, column_name TEXT NOT NULL,
              geometry_type_name TEXT NOT NULL, srs_id INTEGER NOT NULL,
              z INTEGER, m INTEGER,
              PRIMARY KEY (table_name, column_name));
            CREATE TABLE features (
              fid INTEGER PRIMARY KEY AUTOINCREMENT,
              entity_id TEXT, entity_class TEXT, attributes TEXT, geom BLOB);
            """)
            conn.execute(
                "INSERT INTO gpkg_spatial_ref_sys VALUES "
                "('WGS 84 lon/lat',4326,'EPSG',4326,'',NULL)")
            conn.execute(
                "INSERT INTO gpkg_contents (table_name,data_type,identifier,"
                "srs_id) VALUES ('features','features','release',4326)")
            conn.execute(
                "INSERT INTO gpkg_geometry_columns VALUES "
                "('features','geom','GEOMETRY',4326,0,0)")
            for f in features:
                props = f["properties"]
                geom = f.get("geometry")
                blob = None
                if geom:
                    shp = shp_shape(geom)
                    wkb = shapely_wkb.dumps(shp)
                    blob = (b"GP" + bytes([0, 0])
                            + (4326).to_bytes(4, "little") + wkb)
                conn.execute(
                    "INSERT INTO features (entity_id, entity_class,"
                    " attributes, geom) VALUES (?,?,?,?)",
                    (props.get("entity_id"), props.get("entity_class"),
                     json.dumps({k: v for k, v in props.items()
                                 if not k.startswith("attr:")},
                                sort_keys=True, default=str), blob))
            conn.commit()
            conn.close()
            with open(tmp, "rb") as fh:
                return fh.read()
        finally:
            try:
                Path(tmp).unlink()
            except OSError:
                pass

    # ---------------- activation / rollback ----------------

    def _next_key(self) -> str:
        n = self.conn.execute(
            "SELECT count(*) FROM releases").fetchone()[0] + 1
        return f"rel-{datetime.now(UTC):%Y%m%d}-{n:03d}"

    def _next_version(self) -> int:
        r = self.conn.execute(
            "SELECT COALESCE(max(version),0)+1 FROM releases").fetchone()
        return int(r[0])

    def _manifest_gates(self, manifest: dict) -> None:
        """Licence gates re-checked against a stored manifest — used by
        both activate() and rollback() so neither path can activate a
        release that would fail build-time gates (review 3, finding 4)."""
        lic = manifest.get("licence", {})
        mdomains = set(lic.get("entity_domains", []))
        mdomains.update(lic.get("source_record_domains", []))
        bad = [d for d in mdomains
               if d not in _ALLOWED_DOMAINS or d == "unclassified"]
        if bad:
            raise ReleaseError(f"manifest licence gate failed: {bad}")
        if "osm" in mdomains and mdomains - {"osm"}:
            raise ReleaseError("OSM isolation violated in manifest")
        if "restricted" in mdomains:
            raise ReleaseError("restricted domain requires explicit handling")

    def _verify_artifacts(self, release_id: str) -> None:
        """Re-hash every stored artifact file and the manifest file at
        activation/rollback time — a tampered or missing file must not
        activate silently (review 3, finding 2)."""
        rows = self.conn.execute(
            "SELECT kind, locator, sha256 FROM release_artifacts"
            " WHERE release_id=%s", (release_id,)).fetchall()
        if not rows:
            raise ReleaseError(f"release {release_id} has no artifacts")
        for _kind, locator, sha in rows:
            try:
                data = read_ref(locator)
            except Exception as exc:
                raise ReleaseError(
                    f"artifact unreadable: {locator} ({exc})") from exc
            if _sha(data) != sha:
                raise ReleaseError(f"artifact checksum mismatch: {locator}")

    def activate(self, release_id: str, reason: str | None = None) -> dict:
        """Policy-controlled activation: verifies stored artifacts and
        re-runs licence gates on the stored manifest, retires the current
        active release, marks this one active, and appends an activation
        event."""
        row = self.conn.execute(
            "SELECT release_id, status, manifest, licence_domains"
            " FROM releases WHERE release_id=%s", (release_id,)).fetchone()
        if not row:
            raise ReleaseError(f"release {release_id} not found")
        rid, status, manifest, domains = row
        if status == "active":
            return {"release_id": str(rid), "status": "active",
                    "idempotent_replay": True}
        if status != "built":
            raise ReleaseError(f"release {rid} status={status}; only "
                               "'built' releases can activate")
        self._verify_artifacts(str(rid))
        self._manifest_gates(manifest)

        prev = self.conn.execute(
            "SELECT release_id FROM releases WHERE status='active'"
        ).fetchone()
        with self.conn.transaction():
            if prev:
                self.conn.execute(
                    "UPDATE releases SET status='retired', retired_at="
                    " clock_timestamp() WHERE release_id=%s", (prev[0],))
            self.conn.execute(
                "UPDATE releases SET status='active', activated_at="
                " clock_timestamp() WHERE release_id=%s", (rid,))
            self.conn.execute(
                "INSERT INTO release_activations (release_id, action,"
                " previous_release_id, actor, reason)"
                " VALUES (%s,'activate',%s,%s,%s)",
                (rid, prev[0] if prev else None, self.actor, reason))
        # transaction() is a savepoint inside an already-open transaction;
        # commit explicitly so activation survives conn.close() (same
        # convention as canonical proposals.decide)
        self.conn.commit()
        return {"release_id": str(rid), "status": "active",
                "previous_release_id": str(prev[0]) if prev else None}

    def rollback(self, target_release_id: str, reason: str | None = None) -> dict:
        """Rollback = new activation event pointing at a previous release.
        The rolled-back-from release is retired; nothing is rewritten."""
        row = self.conn.execute(
            "SELECT release_id, status, manifest FROM releases"
            " WHERE release_id=%s", (target_release_id,)).fetchone()
        if not row:
            raise ReleaseError(f"release {target_release_id} not found")
        rid, status, manifest = row
        if status == "active":
            return {"release_id": str(rid), "status": "active",
                    "idempotent_replay": True}
        if status != "retired":
            # rollback may only reactivate a previously-active release —
            # never a 'built' one that skipped gates (review 3, finding 4)
            raise ReleaseError(
                f"release {rid} status={status}; rollback targets must be "
                "'retired' (previously activated) releases")
        self._verify_artifacts(str(rid))
        self._manifest_gates(manifest)
        current = self.conn.execute(
            "SELECT release_id FROM releases WHERE status='active'"
        ).fetchone()
        with self.conn.transaction():
            if current:
                self.conn.execute(
                    "UPDATE releases SET status='retired', retired_at="
                    " clock_timestamp() WHERE release_id=%s", (current[0],))
            self.conn.execute(
                "UPDATE releases SET status='active', activated_at="
                " clock_timestamp() WHERE release_id=%s", (rid,))
            self.conn.execute(
                "INSERT INTO release_activations (release_id, action,"
                " previous_release_id, actor, reason)"
                " VALUES (%s,'rollback',%s,%s,%s)",
                (rid, current[0] if current else None, self.actor, reason))
        self.conn.commit()
        return {"release_id": str(rid), "status": "active",
                "rolled_back_from": str(current[0]) if current else None}
