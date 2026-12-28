"""Canonical domain service (M2/GEO-0004).

Boundary rules enforced here:
- Evidence/staging writes (observations, assertions, candidate relationships,
  candidate external-id mappings, source_records via extraction) are direct.
- Canonical writes (entities, representations, accepted relationships,
  confirmed mappings, lifecycle changes) happen ONLY inside proposal
  acceptance, atomically, with a ChangeEvent.
"""
from __future__ import annotations

import json
from datetime import date, datetime, UTC
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from . import ids
from .geometry import GeometryInput, normalize_geometry


def utcnow() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return utcnow().date()


class DomainError(Exception):
    pass


class NotFound(DomainError):
    pass


class Conflict(DomainError):
    pass


class CanonicalService:
    def __init__(self, conn: psycopg.Connection, actor: str = "meridian/service",
                 trusted: bool = False):
        self.conn = conn
        self.actor = actor
        # trusted=True is set ONLY by ProposalService when applying an
        # accepted proposal — it unlocks canonical-status writes
        # (accepted relationships, confirmed mappings, superseded assertions)
        # that are otherwise rejected at this boundary.
        self.trusted = trusted

    # ================= registry anchors =================

    def upsert_source(self, source_id: str, record: dict) -> None:
        self.conn.execute(
            "INSERT INTO sources (source_id, record) VALUES (%s, %s) "
            "ON CONFLICT (source_id) DO NOTHING",
            (source_id, Jsonb(record)),
        )

    def upsert_dataset(self, dataset_id: str, provider_id: str, record: dict) -> None:
        self.upsert_source(provider_id, record.get("provider", {}))
        self.conn.execute(
            "INSERT INTO datasets (dataset_id, provider_id, record) VALUES (%s,%s,%s) "
            "ON CONFLICT (dataset_id) DO NOTHING",
            (dataset_id, provider_id, Jsonb(record)),
        )

    def upsert_release(self, release_id: str, dataset_id: str, version: str,
                       licence_domains: list[str], record: dict,
                       snapshot_sha256: str | None = None) -> None:
        self.conn.execute(
            "INSERT INTO dataset_releases (release_id, dataset_id, version, "
            "snapshot_sha256, licence_domains, record) VALUES (%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (release_id) DO NOTHING",
            (release_id, dataset_id, version, snapshot_sha256,
             licence_domains, Jsonb(record)),
        )

    def upsert_asset(self, asset_id: str, release_id: str, locator: str,
                     sha256: str | None = None, size_bytes: int | None = None,
                     format: str | None = None) -> None:
        self.conn.execute(
            "INSERT INTO assets (asset_id, release_id, locator, sha256, size_bytes, format) "
            "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (asset_id) DO NOTHING",
            (asset_id, release_id, locator, sha256, size_bytes, format),
        )

    # ================= evidence writes (non-canonical) =================

    def record_observation(self, observer: str, method: str, method_version: str,
                           observed_at: datetime | None = None,
                           claimed_valid_from: date | None = None,
                           claimed_valid_to: date | None = None,
                           confidence: float | None = None,
                           artifacts: list | None = None,
                           metadata: dict | None = None) -> str:
        oid = str(ids.uuid7())
        self.conn.execute(
            "INSERT INTO observations (observation_id, observer, method, method_version,"
            " observed_at, claimed_valid_from, claimed_valid_to, confidence, artifacts, metadata)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (oid, observer, method, method_version, observed_at or utcnow(),
             claimed_valid_from, claimed_valid_to, confidence,
             Jsonb(artifacts or []), Jsonb(metadata or {})),
        )
        return oid

    _EVIDENCE_ASSERTION_STATUS = {"current", "disputed", "retracted"}
    _ASSERTION_INSERT = (
        "INSERT INTO assertions (assertion_id, subject_type, subject_id, predicate,"
        " object_type, object_id, value, valid_from, valid_to, valid_from_precision,"
        " valid_to_precision, confidence, method, status, origin_type, origin_id,"
        " licence_domains, created_by)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
    )

    def _pack_assertion_insert(self, subject_type: str, subject_id: str, predicate: str,
                       value: Any = None, object_type: str | None = None,
                       object_id: str | None = None,
                       valid_from: date | None = None, valid_to: date | None = None,
                       valid_from_precision: str | None = None,
                       valid_to_precision: str | None = None,
                       confidence: float | None = None, method: str | None = None,
                       origin_type: str = "process", origin_id: str | None = None,
                       licence_domains: list[str] | None = None,
                       status: str = "current",
                       created_by: str | None = None) -> tuple:
        if status == "superseded" and not self.trusted:
            raise DomainError(
                "status='superseded' is set only by accepted assertion_supersede "
                "proposals — submit a proposal instead")
        if valid_to is not None and valid_from is not None and valid_to <= valid_from:
            raise DomainError("valid_to must be after valid_from ([) semantics)")
        aid = str(ids.uuid7())
        return (
            aid, subject_type, subject_id, predicate, object_type, object_id,
            Jsonb(value) if value is not None else None,
            valid_from, valid_to, valid_from_precision, valid_to_precision,
            confidence, method, status, origin_type, origin_id,
            licence_domains or [], created_by or self.actor,
        )

    def record_assertion(self, subject_type: str, subject_id: str, predicate: str,
                         value: Any = None, object_type: str | None = None,
                         object_id: str | None = None,
                         valid_from: date | None = None, valid_to: date | None = None,
                         valid_from_precision: str | None = None,
                         valid_to_precision: str | None = None,
                         confidence: float | None = None, method: str | None = None,
                         origin_type: str = "process", origin_id: str | None = None,
                         licence_domains: list[str] | None = None,
                         status: str = "current",
                         created_by: str | None = None) -> str:
        row = self._pack_assertion_insert(
            subject_type, subject_id, predicate, value=value,
            object_type=object_type, object_id=object_id,
            valid_from=valid_from, valid_to=valid_to,
            valid_from_precision=valid_from_precision,
            valid_to_precision=valid_to_precision,
            confidence=confidence, method=method, origin_type=origin_type,
            origin_id=origin_id, licence_domains=licence_domains,
            status=status, created_by=created_by)
        self.conn.execute(self._ASSERTION_INSERT, row)
        return row[0]

    def record_assertions(self, rows: list[dict[str, Any]]) -> list[str]:
        """Insert many assertions in one round-trip. Same validation as
        ``record_assertion``. Used by accepted ``entity_create`` apply."""
        prepared = []
        ids_out: list[str] = []
        for row in rows:
            packed = self._pack_assertion_insert(
                row["subject_type"], row["subject_id"], row["predicate"],
                value=row.get("value"),
                object_type=row.get("object_type"),
                object_id=row.get("object_id"),
                valid_from=row.get("valid_from"),
                valid_to=row.get("valid_to"),
                valid_from_precision=row.get("valid_from_precision"),
                valid_to_precision=row.get("valid_to_precision"),
                confidence=row.get("confidence"),
                method=row.get("method"),
                origin_type=row.get("origin_type", "process"),
                origin_id=row.get("origin_id"),
                licence_domains=row.get("licence_domains"),
                status=row.get("status", "current"),
                created_by=row.get("created_by"))
            prepared.append(packed)
            ids_out.append(packed[0])
        if not prepared:
            return []
        with self.conn.cursor() as cur:
            cur.executemany(self._ASSERTION_INSERT, prepared)
        return ids_out

    def record_relationship(self, rel_type: str, subject_id, object_id,
                            status: str = "candidate",
                            valid_from: date | None = None, valid_to: date | None = None,
                            confidence: float | None = None,
                            provenance_ids: list | None = None,
                            licence_domains: list[str] | None = None,
                            created_by: str | None = None) -> str:
        if status == "accepted" and not self.trusted:
            raise DomainError(
                "status='accepted' relationships are created only by accepted "
                "relationship_add proposals — submit a proposal instead")
        allowed = {"candidate", "disputed", "rejected"}
        if self.trusted:
            allowed.add("accepted")
        if status not in allowed:
            raise DomainError(f"invalid relationship status {status!r}")
        rid = str(ids.uuid7())
        self.conn.execute(
            "INSERT INTO relationships (relationship_id, rel_type, subject_id, object_id,"
            " valid_from, valid_to, status, confidence, provenance_ids, licence_domains, created_by)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (rid, rel_type, str(subject_id), str(object_id), valid_from, valid_to,
             status, confidence, [str(p) for p in (provenance_ids or [])],
             licence_domains or [], created_by or self.actor),
        )
        return rid

    def map_external_id(self, namespace: str, external_id: str,
                        entity_id=None, source_record_id=None,
                        provider_id: str | None = None, status: str = "candidate",
                        valid_from: date | None = None, valid_to: date | None = None,
                        licence_domains: list[str] | None = None) -> str:
        if status == "confirmed" and not self.trusted:
            raise DomainError(
                "status='confirmed' mappings are created only by accepted "
                "external_id_map proposals — submit a proposal instead")
        allowed = {"candidate", "conflicted", "rejected"}
        if self.trusted:
            allowed.add("confirmed")
        if status not in allowed:
            raise DomainError(f"invalid mapping status {status!r}")
        mid = str(ids.uuid7())
        self.conn.execute(
            "INSERT INTO external_identifier_mappings (mapping_id, entity_id,"
            " source_record_id, namespace, external_id, provider_id, status,"
            " valid_from, valid_to, licence_domains)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (mid, str(entity_id) if entity_id else None,
             str(source_record_id) if source_record_id else None,
             namespace, external_id, provider_id, status, valid_from, valid_to,
             licence_domains or []),
        )
        return mid

    # ================= extraction runs =================

    def begin_extraction(self, snapshot_sha256: str, dataset_id: str,
                         adapter: str, adapter_version: str,
                         schema_map_version: str,
                         release_id: str | None = None, asset_id: str | None = None) -> str:
        rid = str(ids.uuid7())
        self.conn.execute(
            "INSERT INTO extraction_runs (run_id, snapshot_sha256, dataset_id, release_id,"
            " asset_id, adapter, adapter_version, schema_map_version)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (rid, snapshot_sha256, dataset_id, release_id, asset_id,
             adapter, adapter_version, schema_map_version),
        )
        return rid

    def record_source_record(self, run_id: str, dataset_id: str, snapshot_sha256: str,
                             source_native_id: str, adapter: str, adapter_version: str,
                             attributes: dict, licence_domain: str,
                             release_id: str | None = None, asset_id: str | None = None,
                             record_locator: str | None = None,
                             geometry_wkb: bytes | None = None,
                             geometry_format: str | None = None,
                             source_crs: str | None = None,
                             axis_order: str | None = None) -> tuple[str, bool]:
        """Insert staging record. Returns (source_record_id, inserted).
        Idempotent: duplicate (dataset, snapshot, native id, adapter, version)
        returns existing row, inserted=False."""
        srid = str(ids.uuid7())
        cur = self.conn.execute(
            "INSERT INTO source_records (source_record_id, run_id, dataset_id, release_id,"
            " asset_id, snapshot_sha256, source_native_id, record_locator, attributes,"
            " geometry_wkb, geometry_format, source_crs, axis_order, licence_domain,"
            " adapter, adapter_version)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
            " ON CONFLICT (dataset_id, snapshot_sha256, source_native_id, adapter,"
            " adapter_version) WHERE adapter IS NOT NULL DO NOTHING"
            " RETURNING source_record_id",
            (srid, run_id, dataset_id, release_id, asset_id, snapshot_sha256,
             source_native_id, record_locator, Jsonb(attributes),
             psycopg.Binary(geometry_wkb) if geometry_wkb else None,
             geometry_format, source_crs, axis_order, licence_domain,
             adapter, adapter_version),
        )
        row = cur.fetchone()
        if row:
            return row[0], True
        existing = self.conn.execute(
            "SELECT source_record_id FROM source_records WHERE dataset_id=%s"
            " AND snapshot_sha256=%s AND source_native_id=%s AND adapter=%s"
            " AND adapter_version=%s",
            (dataset_id, snapshot_sha256, source_native_id, adapter, adapter_version),
        ).fetchone()
        return (existing[0], False) if existing else (_raise_no_row(), False)

    def record_source_records(self, rows: list[dict[str, Any]], *, run_id: str,
                              dataset_id: str, snapshot_sha256: str,
                              adapter: str, adapter_version: str,
                              licence_domain: str,
                              release_id: str | None = None,
                              asset_id: str | None = None) -> int:
        """Stage many records from one snapshot in a single statement.

        Same idempotency rule as ``record_source_record``; returns how many
        rows were new. All-or-nothing: the caller isolates bad records."""
        if not rows:
            return 0
        cur = self.conn.execute(
            "INSERT INTO source_records (source_record_id, run_id, dataset_id,"
            " release_id, asset_id, snapshot_sha256, source_native_id,"
            " record_locator, attributes, geometry_wkb, geometry_format,"
            " source_crs, axis_order, licence_domain, adapter, adapter_version)"
            " SELECT t.srid, %s, %s, %s, %s, %s, t.native_id, t.locator,"
            " t.attrs::jsonb, t.wkb, t.fmt, t.crs, t.axis, %s, %s, %s"
            " FROM unnest(%s::uuid[], %s::text[], %s::text[], %s::text[],"
            " %s::bytea[], %s::text[], %s::text[], %s::text[])"
            " AS t(srid, native_id, locator, attrs, wkb, fmt, crs, axis)"
            " ON CONFLICT (dataset_id, snapshot_sha256, source_native_id, adapter,"
            " adapter_version) WHERE adapter IS NOT NULL DO NOTHING",
            (run_id, dataset_id, release_id, asset_id, snapshot_sha256,
             licence_domain, adapter, adapter_version,
             [str(ids.uuid7()) for _ in rows],
             [r["source_native_id"] for r in rows],
             [r.get("record_locator") for r in rows],
             [json.dumps(r["attributes"]) for r in rows],
             [r.get("geometry_wkb") for r in rows],
             [r.get("geometry_format") for r in rows],
             [r.get("source_crs") for r in rows],
             [r.get("axis_order") for r in rows]))
        return cur.rowcount

    def finish_extraction(self, run_id: str, status: str = "completed",
                          records_seen: int = 0, records_accepted: int = 0,
                          records_rejected: int = 0, warnings: list | None = None,
                          error: str | None = None, output_ref: str | None = None) -> None:
        self.conn.execute(
            "UPDATE extraction_runs SET status=%s, records_seen=%s, records_accepted=%s,"
            " records_rejected=%s, warnings=%s, error=%s, finished_at=clock_timestamp(), output_ref=%s"
            " WHERE run_id=%s",
            (status, records_seen, records_accepted, records_rejected,
             Jsonb(warnings or []), error, output_ref, run_id),
        )

    # ================= canonical writes via proposals =================
    # (implemented in proposals.py to keep this module readable)

    # ================= queries =================

    def get_entity(self, entity_id) -> dict | None:
        row = self.conn.execute(
            "SELECT entity_id, entity_class, lifecycle_status, public_id,"
            " predecessor_id, successor_id, licence_domains, created_at, retired_at"
            " FROM entities WHERE entity_id=%s", (str(entity_id),),
        ).fetchone()
        return self._entity_row(row) if row else None

    @staticmethod
    def _entity_row(r) -> dict:
        return {
            "entity_id": str(r[0]), "entity_class": r[1], "lifecycle_status": r[2],
            "public_id": r[3], "predecessor_id": str(r[4]) if r[4] else None,
            "successor_id": str(r[5]) if r[5] else None, "licence_domains": list(r[6] or []),
            "created_at": r[7].isoformat() if r[7] else None,
            "retired_at": r[8].isoformat() if r[8] else None,
        }

    def get_entity_by_public_id(self, public_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT entity_id FROM entities WHERE public_id=%s", (public_id,),
        ).fetchone()
        return self.get_entity(row[0]) if row else None

    def _entity_family(self, entity_id, conn=None) -> list[str]:
        """entity + all predecessors merged/split into it (transitively).

        Merge lineage: predecessor.successor_id -> survivor. Split lineage:
        part.predecessor_id -> parent (parts are NEW entities; family for a
        part is itself — parent history is reachable via relationships).
        """
        c = conn or self.conn
        out, seen, frontier = [], {str(entity_id)}, [str(entity_id)]
        while frontier:
            cur = frontier.pop()
            for r in c.execute(
                "SELECT entity_id FROM entities WHERE successor_id=%s"
                " AND lifecycle_status='merged'", (cur,)):
                eid = str(r[0])
                if eid not in seen:
                    seen.add(eid)
                    out.append(eid)
                    frontier.append(eid)
        return out

    def assertions_for(self, subject_type: str, subject_id: str,
                       as_of_world: date | None = None,
                       as_of_tx: datetime | None = None,
                       include_superseded: bool = False,
                       include_merged: bool = True) -> list[dict]:
        """Bitemporal query. Defaults: current belief (superseded_at IS NULL,
        status != 'retracted') about now-open world time. as_of_world filters
        valid-time; as_of_tx filters transaction-time. include_merged unions
        assertions of entities merged into this one (their history is
        preserved on the predecessor rows)."""
        subject_ids = [str(subject_id)]
        if include_merged and subject_type == "entity":
            subject_ids += self._entity_family(subject_id)
        sql = (
            "SELECT assertion_id, subject_type, subject_id, predicate, object_type,"
            " object_id, value, valid_from, valid_to, valid_from_precision,"
            " valid_to_precision, recorded_at, superseded_at, confidence, method,"
            " status, origin_type, origin_id, licence_domains, created_by"
            " FROM assertions WHERE subject_type=%s AND subject_id = ANY(%s)"
        )
        params: list = [subject_type, subject_ids]
        if as_of_world is not None:
            sql += " AND (valid_from IS NULL OR valid_from <= %s)" \
                   " AND (valid_to IS NULL OR valid_to > %s)"
            params += [as_of_world, as_of_world]
        if as_of_tx is not None:
            sql += " AND recorded_at <= %s" \
                   " AND (superseded_at IS NULL OR superseded_at > %s)"
            params += [as_of_tx, as_of_tx]
        elif not include_superseded:
            sql += " AND superseded_at IS NULL AND status != 'retracted'"
        sql += " ORDER BY recorded_at, assertion_id"
        return [self._assertion_row(r) for r in self.conn.execute(sql, params)]

    @staticmethod
    def _assertion_row(r) -> dict:
        return {
            "assertion_id": str(r[0]), "subject_type": r[1], "subject_id": r[2],
            "predicate": r[3], "object_type": r[4], "object_id": r[5],
            "value": r[6], "valid_from": str(r[7]) if r[7] else None,
            "valid_to": str(r[8]) if r[8] else None,
            "valid_from_precision": r[9], "valid_to_precision": r[10],
            "recorded_at": r[11].isoformat() if r[11] else None,
            "superseded_at": r[12].isoformat() if r[12] else None,
            "confidence": float(r[13]) if r[13] is not None else None,
            "method": r[14], "status": r[15], "origin_type": r[16],
            "origin_id": str(r[17]) if r[17] else None,
            "licence_domains": list(r[18] or []), "created_by": r[19],
        }

    def representations_for(self, entity_id, as_of_world: date | None = None,
                            as_of_tx: datetime | None = None,
                            include_merged: bool = True) -> list[dict]:
        entity_ids = [str(entity_id)]
        if include_merged:
            entity_ids += self._entity_family(entity_id)
        sql = (
            "SELECT representation_id, entity_id, geometry_version_id, attributes,"
            " attribute_states, valid_from, valid_to, recorded_at, superseded_at,"
            " licence_domains, created_by FROM representations"
            " WHERE entity_id = ANY(%s)"
        )
        params: list = [entity_ids]
        if as_of_world is not None:
            sql += " AND (valid_from IS NULL OR valid_from <= %s)" \
                   " AND (valid_to IS NULL OR valid_to > %s)"
            params += [as_of_world, as_of_world]
        if as_of_tx is not None:
            sql += " AND recorded_at <= %s" \
                   " AND (superseded_at IS NULL OR superseded_at > %s)"
            params += [as_of_tx, as_of_tx]
        else:
            sql += " AND superseded_at IS NULL"
        sql += " ORDER BY recorded_at, representation_id"
        rows = self.conn.execute(sql, params).fetchall()
        return [
            {
                "representation_id": str(r[0]), "entity_id": str(r[1]),
                "geometry_version_id": str(r[2]) if r[2] else None,
                "attributes": r[3], "attribute_states": r[4],
                "valid_from": str(r[5]) if r[5] else None,
                "valid_to": str(r[6]) if r[6] else None,
                "recorded_at": r[7].isoformat() if r[7] else None,
                "superseded_at": r[8].isoformat() if r[8] else None,
                "licence_domains": list(r[9] or []), "created_by": r[10],
            }
            for r in rows
        ]

    def current_representation(self, entity_id) -> dict | None:
        reps = self.representations_for(entity_id)
        return reps[-1] if reps else None

    def geometry_versions_for(self, entity_id=None, as_of: date | None = None,
                              include_merged: bool = True) -> list[dict]:
        sql = ("SELECT geometry_version_id, entity_id, parent_version_id, geom_type,"
               " source_crs, axis_order, crs_status, transform, validity,"
               " transform->>'validity_detail' AS validity_detail, valid_from, valid_to, recorded_at, superseded_at,"
               " licence_domains, created_by, ST_AsGeoJSON(geom) "
               "FROM geometry_versions WHERE 1=1")
        params: list = []
        if entity_id is not None:
            entity_ids = [str(entity_id)] + (self._entity_family(entity_id)
                                             if include_merged else [])
            sql += " AND entity_id = ANY(%s)"
            params.append(entity_ids)
        if as_of is not None:
            sql += " AND (valid_from IS NULL OR valid_from <= %s)" \
                   " AND (valid_to IS NULL OR valid_to > %s)"
            params += [as_of, as_of]
        sql += " AND superseded_at IS NULL ORDER BY recorded_at, geometry_version_id"
        out = []
        for r in self.conn.execute(sql, params):
            out.append({
                "geometry_version_id": str(r[0]),
                "entity_id": str(r[1]) if r[1] else None,
                "parent_version_id": str(r[2]) if r[2] else None,
                "geom_type": r[3], "source_crs": r[4], "axis_order": r[5],
                "crs_status": r[6], "transform": r[7], "validity": r[8],
                "validity_detail": r[9],
                "valid_from": str(r[10]) if r[10] else None,
                "valid_to": str(r[11]) if r[11] else None,
                "recorded_at": r[12].isoformat() if r[12] else None,
                "superseded_at": r[13].isoformat() if r[13] else None,
                "licence_domains": list(r[14] or []), "created_by": r[15],
                "geom_geojson": json.loads(r[16]) if r[16] else None,
            })
        return out

    def add_geometry_version(self, entity_id, gi: GeometryInput,
                             valid_from: date | None = None,
                             valid_to: date | None = None,
                             parent_version_id: str | None = None,
                             licence_domains: list[str] | None = None,
                             created_by: str | None = None) -> dict:
        """Normalize + store a geometry version. Invalid input is preserved
        verbatim and quarantined. Supersedes (transaction-time) current
        versions of the same entity whose valid window overlaps the new one;
        disjoint windows coexist (bitemporal). Repairs create a NEW version
        via parent_version_id — never an in-place fix."""
        norm = normalize_geometry(gi)
        gvid = str(ids.uuid7())
        # supersede current versions with overlapping valid window
        # ([) overlap: existing.valid_from < new_end AND existing.valid_to > new_start;
        # NULL bounds are open)
        if entity_id is not None:
            from datetime import date as _date
            new_start = valid_from or _date.min
            new_end = valid_to or _date.max
            self.conn.execute(
                "UPDATE geometry_versions SET superseded_at=clock_timestamp()"
                " WHERE entity_id=%s AND superseded_at IS NULL"
                " AND (valid_from IS NULL OR valid_from < %s)"
                " AND (valid_to IS NULL OR valid_to > %s)",
                (str(entity_id), new_end, new_start))
        geom_meta = {}
        if norm.geom_wkb and norm.validity == "valid":
            from .geometry import geometry_meta
            geom_meta = geometry_meta(norm.geom_wkb)
        # The id is generated here, so no RETURNING: reading a row back would
        # force a round trip inside a pipelined apply.
        self.conn.execute(
            "INSERT INTO geometry_versions (geometry_version_id, entity_id,"
            " parent_version_id, geom, geom_type, source_geometry_wkb, source_crs,"
            " axis_order, crs_status, transform, validity, valid_from, valid_to,"
            " licence_domains, created_by)"
            " VALUES (%s,%s,%s,ST_GeomFromWKB(%s,4326),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (gvid, str(entity_id) if entity_id else None, parent_version_id,
             psycopg.Binary(norm.geom_wkb) if norm.geom_wkb and norm.validity == "valid" else None,
             geom_meta.get("type"),
             psycopg.Binary(norm.source_wkb) if norm.source_wkb else None,
             norm.source_crs, norm.axis_order, norm.crs_status,
             Jsonb({**norm.transform, "derivation": norm.derivation,
                    "notes": norm.notes, "warnings": norm.warnings,
                    "height_type": norm.height_type,
                    "validity_detail": norm.validity_detail}),
             norm.validity, valid_from, valid_to,
             licence_domains or [], created_by or self.actor),
        )
        return {"geometry_version_id": gvid,
                "validity": norm.validity, "crs_status": norm.crs_status,
                "warnings": norm.warnings, "notes": norm.notes,
                "derivation": norm.derivation}

    def resolve_external_id(self, namespace: str, external_id: str,
                            as_of: date | None = None) -> list[dict]:
        sql = ("SELECT mapping_id, entity_id, source_record_id, namespace, external_id,"
               " provider_id, status, valid_from, valid_to, recorded_at, superseded_at"
               " FROM external_identifier_mappings WHERE namespace=%s AND external_id=%s")
        params: list = [namespace, external_id]
        if as_of is not None:
            sql += " AND (valid_from IS NULL OR valid_from <= %s)" \
                   " AND (valid_to IS NULL OR valid_to > %s)"
            params += [as_of, as_of]
        sql += " AND superseded_at IS NULL ORDER BY recorded_at"
        return [
            {
                "mapping_id": str(r[0]),
                "entity_id": str(r[1]) if r[1] else None,
                "source_record_id": str(r[2]) if r[2] else None,
                "namespace": r[3], "external_id": r[4], "provider_id": r[5],
                "status": r[6],
                "valid_from": str(r[7]) if r[7] else None,
                "valid_to": str(r[8]) if r[8] else None,
                "recorded_at": r[9].isoformat() if r[9] else None,
                "superseded_at": r[10].isoformat() if r[10] else None,
            }
            for r in self.conn.execute(sql, params)
        ]

    def provenance_for(self, from_type: str, from_id: str,
                       direction: str = "out", depth: int = 10) -> list[dict]:
        """Walk provenance_links. direction 'out' follows from→to."""
        col_from, col_to = ("from_type","from_id") if direction == "out" else ("to_type","to_id")
        seen, frontier, out = set(), [(from_type, from_id)], []
        for _ in range(depth):
            if not frontier:
                break
            next_frontier = []
            for ft, fid in frontier:
                for r in self.conn.execute(
                    "SELECT to_type, to_id, relation FROM provenance_links"
                    " WHERE from_type=%s AND from_id=%s" if direction == "out"
                    else "SELECT from_type, from_id, relation FROM provenance_links"
                    " WHERE to_type=%s AND to_id=%s",
                    (ft, fid),
                ):
                    # report the edge in canonical from->to orientation
                    if direction == "out":
                        edge_from, edge_to = [ft, fid], [r[0], str(r[1])]
                    else:
                        edge_from, edge_to = [r[0], str(r[1])], [ft, fid]
                    out.append({"from": edge_from, "to": edge_to,
                                "relation": r[2]})
                    key = (r[0], str(r[1]))
                    if key not in seen:
                        seen.add(key)
                        next_frontier.append(key)
            frontier = next_frontier
        return out

    def link(self, from_type: str, from_id, to_type: str, to_id,
             relation: str) -> None:
        self.conn.execute(
            "INSERT INTO provenance_links (from_type, from_id, to_type, to_id, relation)"
            " VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (from_type, str(from_id), to_type, str(to_id), relation),
        )

    def change_history(self, entity_id, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            "SELECT change_event_id, event_type, proposal_id, affected_ids, actor,"
            " reason, occurred_at FROM change_events"
            " WHERE affected_ids @> %s::jsonb ORDER BY occurred_at DESC LIMIT %s",
            (json.dumps([str(entity_id)]), limit),
        ).fetchall()
        return [
            {"change_event_id": str(r[0]), "event_type": r[1],
             "proposal_id": str(r[2]) if r[2] else None,
             "affected_ids": r[3], "actor": r[4], "reason": r[5],
             "occurred_at": r[6].isoformat() if r[6] else None}
            for r in rows
        ]


def _raise_no_row():
    raise Conflict("source record insert conflicted but no existing row found")
