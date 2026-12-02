"""Proposal pipeline: submit -> verdicts -> policy decision -> atomic apply.

The ONLY path that mutates canonical tables (entities, representations,
accepted relationships, confirmed mappings, lifecycle transitions).
Everything runs inside one transaction per decision.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import psycopg
from psycopg.types.json import Jsonb

from datetime import date as _date

from . import ids, schema_check
from .policy import POLICY_VERSION, Check, evaluate
from .service import CanonicalService, DomainError, utcnow

PROPOSAL_STATUS_FLOW = {
    "proposed": {"validating", "accepted", "rejected", "quarantined", "failed"},
    "validating": {"accepted", "rejected", "quarantined", "failed", "proposed"},
    "accepted": set(),
    "rejected": set(),
    "quarantined": {"validating", "accepted", "rejected", "quarantined"},
    "superseded": set(),
    "failed": {"validating"},        # retry allowed
}


class ProposalService:
    def __init__(self, conn: psycopg.Connection, actor: str = "meridian/proposals"):
        self.conn = conn
        self.actor = actor
        self.svc = CanonicalService(conn, actor=actor)

    # ---------------- submit ----------------

    def submit(self, proposal_type: str, payload: dict,
               licence_domains: list[str], agent_id: str,
               idempotency_key: str, subject_refs: list | None = None,
               confidence: float | None = None,
               agent_version: str | None = None) -> dict:
        """Idempotent submission: same idempotency_key returns existing proposal."""
        proposal_id = str(ids.uuid7())
        payload = _jsonable(payload)
        subject_refs = _jsonable(subject_refs or [])
        licence_domains = list(licence_domains)
        obj = {
            "schema_version": "1.0",
            "proposal_id": proposal_id,
            "proposal_type": proposal_type,
            "subject_refs": subject_refs or [],
            "payload": payload,
            "licence_domains": licence_domains,
            "agent_id": agent_id,
            "agent_version": agent_version,
            "confidence": confidence,
            "idempotency_key": idempotency_key,
            "policy_version": POLICY_VERSION,
            "status": "proposed",
            "created_at": utcnow().isoformat(),
        }
        errors = schema_check.validate(obj, "proposal.schema.json")
        if errors:
            raise DomainError(f"proposal schema invalid: {errors}")
        cur = self.conn.execute(
            "INSERT INTO proposals (proposal_id, proposal_type, subject_refs, payload,"
            " licence_domains, agent_id, agent_version, confidence, idempotency_key,"
            " policy_version, status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
            " ON CONFLICT (idempotency_key) DO NOTHING RETURNING proposal_id",
            (proposal_id, proposal_type, Jsonb(subject_refs or []), Jsonb(payload),
             licence_domains, agent_id, agent_version, confidence,
             idempotency_key, POLICY_VERSION, "proposed"),
        )
        row = cur.fetchone()
        if row:
            return {"proposal_id": str(row[0]), "status": "proposed",
                    "idempotent_replay": False}
        existing = self.conn.execute(
            "SELECT proposal_id, status FROM proposals WHERE idempotency_key=%s",
            (idempotency_key,),
        ).fetchone()
        return {"proposal_id": str(existing[0]), "status": existing[1],
                "idempotent_replay": True}

    # ---------------- verdicts ----------------

    def record_verdict(self, proposal_id: str, verifier_id: str,
                       verifier_version: str, verdict: str,
                       findings: list | None = None,
                       evidence_refs: list | None = None) -> str:
        vid = str(ids.uuid7())
        cur = self.conn.execute(
            "INSERT INTO proposal_verdicts (verdict_id, proposal_id, verifier_id,"
            " verifier_version, verdict, findings, evidence_refs)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s)"
            " ON CONFLICT (proposal_id, verifier_id, verifier_version) DO NOTHING"
            " RETURNING verdict_id",
            (vid, proposal_id, verifier_id, verifier_version, verdict,
             Jsonb(findings or []), Jsonb(evidence_refs or [])),
        )
        row = cur.fetchone()
        if not row:
            raise DomainError(
                f"verdict already recorded by {verifier_id}@{verifier_version} "
                "for this proposal — verdicts are immutable")
        return row[0]

    def verdicts_for(self, proposal_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT verdict_id, verifier_id, verifier_version, verdict, findings,"
            " evidence_refs, created_at FROM proposal_verdicts WHERE proposal_id=%s"
            " ORDER BY created_at", (proposal_id,),
        ).fetchall()
        return [
            {"verdict_id": str(r[0]), "verifier_id": r[1], "verifier_version": r[2],
             "verdict": r[3], "findings": r[4], "evidence_refs": r[5],
             "created_at": r[6].isoformat() if r[6] else None}
            for r in rows
        ]

    # ---------------- decision ----------------

    def get_proposal(self, proposal_id: str) -> dict | None:
        r = self.conn.execute(
            "SELECT proposal_id, proposal_type, subject_refs, payload, licence_domains,"
            " agent_id, agent_version, confidence, idempotency_key, policy_version,"
            " status, created_at, decided_at FROM proposals WHERE proposal_id=%s",
            (proposal_id,),
        ).fetchone()
        if not r:
            return None
        return {
            "proposal_id": str(r[0]), "proposal_type": r[1], "subject_refs": r[2],
            "payload": r[3], "licence_domains": list(r[4] or []), "agent_id": r[5],
            "agent_version": r[6], "confidence": float(r[7]) if r[7] is not None else None,
            "idempotency_key": r[8], "policy_version": r[9], "status": r[10],
            "created_at": r[11].isoformat() if r[11] else None,
            "decided_at": r[12].isoformat() if r[12] else None,
        }

    def _transition_ok(self, current: str, new: str) -> bool:
        return new in PROPOSAL_STATUS_FLOW.get(current, set())

    def decide(self, proposal_id: str, decided_by: str | None = None) -> dict:
        """Evaluate policy + verdict gate, record decision, apply if accept.
        Idempotent: re-deciding an already-decided proposal returns the
        recorded decision without re-applying."""
        prop = self.get_proposal(proposal_id)
        if not prop:
            raise DomainError(f"proposal {proposal_id} not found")
        if prop["status"] in ("accepted", "rejected"):
            existing = self.conn.execute(
                "SELECT decision, reasons, policy_version, decided_by, created_at"
                " FROM policy_decisions WHERE proposal_id=%s ORDER BY created_at DESC LIMIT 1",
                (proposal_id,),
            ).fetchone()
            return {"proposal_id": proposal_id, "decision": existing[0],
                    "reasons": existing[1], "policy_version": existing[2],
                    "decided_by": existing[3],
                    "created_at": existing[4].isoformat() if existing[4] else None,
                    "idempotent_replay": True}

        # lock the proposal row for the decision
        self.conn.execute(
            "SELECT proposal_id FROM proposals WHERE proposal_id=%s FOR UPDATE",
            (proposal_id,),
        )
        fresh = self.get_proposal(proposal_id)
        if fresh["status"] in ("accepted", "rejected"):
            self.conn.rollback()
            return self.decide(proposal_id, decided_by)  # replay path

        decision = evaluate(self.conn, fresh)

        # verdict gate: accept requires >=1 pass verdict from non-agent verifier
        verdicts = self.verdicts_for(proposal_id)
        independent_pass = any(
            v["verdict"] == "pass" and v["verifier_id"] != fresh["agent_id"]
            for v in verdicts
        )
        # any 'fail' verdict blocks accept outright — checked before the
        # pass-verdict gate so fail produces reject, not quarantine
        any_fail = any(v["verdict"] == "fail" for v in verdicts)
        if decision.decision == "accept" and any_fail:
            decision.decision = "reject"
            decision.reasons.append("independent verifier returned 'fail'")
        elif decision.decision == "accept" and not independent_pass:
            decision.decision = "quarantine"
            decision.reasons.append(
                "no independent 'pass' verdict from a verifier other than the "
                "proposing agent — agent output alone is not proof")
            decision.checks.append(
                Check("independent_verdict", False, "missing pass verdict"))

        new_status = {"accept": "accepted", "reject": "rejected",
                      "quarantine": "quarantined"}[decision.decision]
        if not self._transition_ok(fresh["status"], new_status) and fresh["status"] != "proposed":
            raise DomainError(
                f"illegal transition {fresh['status']} -> {new_status}")

        from ..observability import incr
        incr(f"proposal.{decision.decision}")
        incr(f"proposal.{fresh['proposal_type']}.{decision.decision}")

        # record decision + transition + (maybe) apply, atomically
        try:
            with self.conn.transaction():
                self._record_decision(proposal_id, decision, decided_by or self.actor)
                self.conn.execute(
                    "UPDATE proposals SET status=%s, decided_at=clock_timestamp() WHERE proposal_id=%s",
                    (new_status, proposal_id),
                )
                change_events = []
                if decision.decision == "accept":
                    change_events = self._apply(self.conn, fresh)
                self.conn.execute(
                    "INSERT INTO change_events (event_type, proposal_id, affected_ids,"
                    " actor, reason, evidence_refs, policy_rule)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    ("proposal_" + ("accepted" if decision.decision == "accept"
                                    else "rejected" if decision.decision == "reject"
                                    else "quarantined"),
                     proposal_id, Jsonb([str(c) for c in _affected_ids(change_events)]),
                     decided_by or self.actor,
                     "; ".join(decision.reasons) or None,
                     Jsonb({"verdict_ids": [v["verdict_id"] for v in verdicts]}),
                     POLICY_VERSION),
                )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        return {
            "proposal_id": proposal_id,
            "decision": decision.decision,
            "proposal_status": new_status,
            "reasons": decision.reasons,
            "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail}
                       for c in decision.checks],
            "policy_version": POLICY_VERSION,
            "idempotent_replay": False,
        }

    # ---------------- internals ----------------

    def _record_decision(self, proposal_id, decision, decided_by):
        self.conn.execute(
            "INSERT INTO policy_decisions (proposal_id, decision, reasons, checks_run,"
            " policy_version, decided_by) VALUES (%s,%s,%s,%s,%s,%s)",
            (proposal_id, decision.decision, Jsonb(decision.reasons),
             Jsonb([{"name": c.name, "ok": c.ok, "detail": c.detail}
                    for c in decision.checks]),
             POLICY_VERSION, decided_by),
        )

    def _change_event(self, event_type, proposal_id, affected, after_ref,
                      reason=None, policy_rule=None):
        ceid = str(ids.uuid7())
        self.conn.execute(
            "INSERT INTO change_events (change_event_id, event_type, proposal_id,"
            " affected_ids, after_ref, actor, reason, policy_rule)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (ceid, event_type, proposal_id, Jsonb(affected), Jsonb(after_ref or {}),
             self.actor, reason, policy_rule),
        )
        return {"change_event_id": ceid, "event_type": event_type,
                "affected_ids": affected}

    def _apply(self, conn, prop: dict) -> list[dict]:
        """Apply an accepted proposal. Runs inside caller's transaction."""
        ptype, payload = prop["proposal_type"], prop["payload"]
        pid = prop["proposal_id"]
        domains = prop["licence_domains"]
        events = []

        if ptype == "entity_create":
            eid = payload.get("entity_id") or str(ids.uuid7())
            eclass = payload["entity_class"]
            self.conn.execute(
                "INSERT INTO entities (entity_id, entity_class, public_id,"
                " licence_domains, predecessor_id, successor_id)"
                " VALUES (%s,%s,%s,%s,NULL,NULL)",
                (eid, eclass, ids.public_id(eid), domains),
            )
            events.append(self._change_event(
                "entity_created", pid, [eid],
                {"entity_id": eid, "entity_class": eclass}))
            # attribute assertions
            for pred, val in (payload.get("attributes") or {}).items():
                self.svc.record_assertion(
                    "entity", eid, pred, value=val,
                    origin_type="process", origin_id=pid,
                    licence_domains=domains, created_by=self.actor)
            return events

        if ptype == "entity_retire":
            eid = payload["entity_id"]
            self.conn.execute(
                "UPDATE entities SET lifecycle_status='retired', retired_at=clock_timestamp()"
                " WHERE entity_id=%s AND lifecycle_status='active'",
                (str(eid),))
            events.append(self._change_event(
                "entity_retired", pid, [eid], {"entity_id": eid},
                reason=payload.get("reason")))
            return events

        if ptype == "assertion_supersede":
            old = payload["old_assertion_id"]
            new = dict(payload["new_assertion"])
            cur = self.conn.execute(
                "UPDATE assertions SET superseded_at=clock_timestamp(), status='superseded'"
                " WHERE assertion_id=%s AND superseded_at IS NULL RETURNING subject_id",
                (str(old),))
            row = cur.fetchone()
            if not row:
                raise DomainError("assertion already superseded")
            na = self.svc.record_assertion(
                new.get("subject_type", "entity"), new.get("subject_id", row[0]),
                new["predicate"], value=new.get("value"),
                object_type=new.get("object_type"), object_id=new.get("object_id"),
                valid_from=_d(new.get("valid_from")), valid_to=_d(new.get("valid_to")),
                valid_from_precision=new.get("valid_from_precision"),
                valid_to_precision=new.get("valid_to_precision"),
                confidence=new.get("confidence"), method=new.get("method"),
                origin_type="process", origin_id=pid,
                licence_domains=domains, created_by=self.actor)
            self.svc.link("assertion", na, "assertion", old, "supersedes")
            events.append(self._change_event(
                "assertion_superseded", pid, [row[0]],
                {"old": old, "new": na}))
            return events

        if ptype == "assertion_add":
            p = payload
            aid = self.svc.record_assertion(
                p["subject_type"], p["subject_id"], p["predicate"],
                value=p.get("value"), object_type=p.get("object_type"),
                object_id=p.get("object_id"),
                valid_from=_d(p.get("valid_from")), valid_to=_d(p.get("valid_to")),
                valid_from_precision=p.get("valid_from_precision"),
                valid_to_precision=p.get("valid_to_precision"),
                confidence=p.get("confidence"), method=p.get("method"),
                origin_type="process", origin_id=pid,
                licence_domains=domains, created_by=self.actor,
                status=p.get("status", "current"))
            events.append(self._change_event(
                "assertion_added", pid, [p["subject_id"]],
                {"assertion_id": aid}))
            return events

        if ptype == "representation_add":
            p = payload
            # supersede current representation for entity
            self.conn.execute(
                "UPDATE representations SET superseded_at=clock_timestamp()"
                " WHERE entity_id=%s AND superseded_at IS NULL",
                (str(p["entity_id"]),))
            rid = str(ids.uuid7())
            self.conn.execute(
                "INSERT INTO representations (representation_id, entity_id,"
                " geometry_version_id, attributes, attribute_states, valid_from,"
                " valid_to, licence_domains, created_by)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (rid, str(p["entity_id"]), p.get("geometry_version_id"),
                 Jsonb(p.get("attributes") or {}),
                 Jsonb(p.get("attribute_states") or {}),
                 _d(p.get("valid_from")), _d(p.get("valid_to")),
                 domains, self.actor))
            # link supporting assertions if provided
            for aid in p.get("assertion_ids") or []:
                self.conn.execute(
                    "INSERT INTO representation_assertion_links"
                    " (representation_id, assertion_id, attribute_key)"
                    " VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    (rid, str(aid), None))
            events.append(self._change_event(
                "representation_added", pid, [p["entity_id"]],
                {"representation_id": rid}))
            return events

        if ptype == "geometry_add":
            p = payload
            from .geometry import GeometryInput
            g = p["geometry"]
            res = self.svc.add_geometry_version(
                p["entity_id"],
                GeometryInput(payload=g.get("payload"),
                              payload_format=g.get("payload_format", "geojson"),
                              source_crs=g.get("source_crs"),
                              axis_order=g.get("axis_order"),
                              height_type=g.get("height_type", "unknown"),
                              transform_hint=g.get("transform_hint") or {}),
                valid_from=_d(p.get("valid_from")), valid_to=_d(p.get("valid_to")),
                parent_version_id=g.get("parent_version_id"),
                licence_domains=domains, created_by=self.actor)
            events.append(self._change_event(
                "geometry_added", pid, [p["entity_id"]],
                {"geometry_version_id": res["geometry_version_id"],
                 "validity": res["validity"], "crs_status": res["crs_status"]}))
            return events

        if ptype == "relationship_add":
            p = payload
            rid = self.svc.record_relationship(
                p["rel_type"], p["subject_id"], p["object_id"],
                status="accepted", valid_from=_d(p.get("valid_from")),
                valid_to=_d(p.get("valid_to")), confidence=p.get("confidence"),
                provenance_ids=p.get("provenance_ids"),
                licence_domains=domains, created_by=self.actor)
            events.append(self._change_event(
                "relationship_added", pid,
                [str(p["subject_id"]), str(p["object_id"])],
                {"relationship_id": rid, "rel_type": p["rel_type"]}))
            return events

        if ptype == "external_id_map":
            p = payload
            mid = self.svc.map_external_id(
                p["namespace"], p["external_id"],
                entity_id=p.get("entity_id"),
                source_record_id=p.get("source_record_id"),
                provider_id=p.get("provider_id"),
                status=p.get("status", "confirmed"),
                valid_from=_d(p.get("valid_from")), valid_to=_d(p.get("valid_to")))
            events.append(self._change_event(
                "external_id_mapped", pid,
                [str(p.get("entity_id") or p.get("source_record_id"))],
                {"mapping_id": mid, "namespace": p["namespace"],
                 "external_id": p["external_id"]}))
            return events

        if ptype == "merge_accept":
            return self._apply_merge(prop)
        if ptype == "split_record":
            return self._apply_split(prop)
        if ptype == "merge_propose":
            # merge_propose only records candidate relationships — canonical
            # merge happens via merge_accept
            events.append(self._change_event(
                "entity_disputed", pid, [str(e) for e in payload.get("entity_ids", [])],
                {"note": "merge proposed; awaiting merge_accept"},
                reason="merge proposal recorded"))
            return events

        raise DomainError(f"no apply handler for proposal_type {ptype}")

    def _apply_merge(self, prop: dict) -> list[dict]:
        p = prop["payload"]
        pid = prop["proposal_id"]
        domains = prop["licence_domains"]
        entity_ids = [str(e) for e in p["entity_ids"]]
        survivor = str(p["survivor_id"])
        predecessors = [e for e in entity_ids if e != survivor]
        events = []

        # predecessor entities -> merged, point at survivor; survivor unchanged id
        for pred in predecessors:
            self.conn.execute(
                "UPDATE entities SET lifecycle_status='merged', successor_id=%s"
                " WHERE entity_id=%s AND lifecycle_status='active'",
                (survivor, pred))
            # current representations/assertions keep history via superseded_at;
            # mark current ones superseded and re-point is NOT done — lineage
            # is via merged_into relationship + change events.
            self.conn.execute(
                "INSERT INTO relationships (relationship_id, rel_type, subject_id,"
                " object_id, status, licence_domains, created_by)"
                " VALUES (%s,'merged_into',%s,%s,'accepted',%s,%s)",
                (str(ids.uuid7()), pred, survivor, domains, self.actor))
            events.append(self._change_event(
                "entity_merged", pid, [pred, survivor],
                {"predecessor": pred, "survivor": survivor},
                reason=p.get("reason")))

        # union licence domains onto survivor (restrictive domains preserved)
        self.conn.execute(
            "UPDATE entities SET licence_domains ="
            " (SELECT array_agg(DISTINCT d) FROM unnest(licence_domains || %s::text[]) d)"
            " WHERE entity_id=%s",
            (domains, survivor))
        # re-point live external mappings of predecessors to survivor
        self.conn.execute(
            "UPDATE external_identifier_mappings SET entity_id=%s"
            " WHERE entity_id = ANY(%s) AND superseded_at IS NULL",
            (survivor, predecessors))
        return events

    def _apply_split(self, prop: dict) -> list[dict]:
        p = prop["payload"]
        pid = prop["proposal_id"]
        domains = prop["licence_domains"]
        parent = str(p["entity_id"])
        events = []
        part_ids = []
        for part in p["parts"]:
            eid = part.get("entity_id") or str(ids.uuid7())
            part_ids.append(eid)
            self.conn.execute(
                "INSERT INTO entities (entity_id, entity_class, public_id,"
                " licence_domains, predecessor_id) VALUES (%s,%s,%s,%s,%s)",
                (eid, part.get("entity_class", "place"), ids.public_id(eid),
                 domains, parent))
            self.conn.execute(
                "INSERT INTO relationships (relationship_id, rel_type, subject_id,"
                " object_id, status, licence_domains, created_by)"
                " VALUES (%s,'split_from',%s,%s,'accepted',%s,%s)",
                (str(ids.uuid7()), eid, parent, domains, self.actor))
            events.append(self._change_event(
                "entity_split", pid, [parent, eid],
                {"parent": parent, "part": eid,
                 "part_class": part.get("entity_class")}))
        self.conn.execute(
            "UPDATE entities SET lifecycle_status='split' WHERE entity_id=%s"
            " AND lifecycle_status='active'", (parent,))
        return events

def _jsonable(obj):
    """Recursively convert UUID/date/etc to JSON-safe primitives."""
    import uuid as _uuid
    from datetime import date as _d_, datetime as _dt_
    if isinstance(obj, _uuid.UUID):
        return str(obj)
    if isinstance(obj, (_d_, _dt_)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    return obj


def _affected_ids(events):
    out = []
    for e in events:
        out.extend(e.get("affected_ids", []))
    return out


def _d(v):
    if v is None or isinstance(v, _date):
        return v
    return _date.fromisoformat(str(v))
