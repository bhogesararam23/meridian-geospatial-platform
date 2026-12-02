"""Deterministic proposal policy engine (policy/1.0).

Checks run in fixed order; every check result is recorded so the decision
is reproducible. Accept requires: all checks pass AND >=1 'pass' verdict
from a verifier other than the proposing agent. Agent agreement alone is
never proof. Quarantine is used for unresolved contradictions or licence
ambiguity — it is a proposal outcome, not an entity lifecycle state.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime

import psycopg
from psycopg.types.json import Jsonb

from .ids import POLICY_VERSION, RELATIONSHIP_TYPES

KNOWN_LICENCE_DOMAINS = {"open", "osm", "restricted", "unclassified"}

# licence-domain compatibility: 'osm' may combine only with 'osm' and
# 'unclassified' evidence for derived claims; mixing osm into 'open'
# publishable output requires the osm domain to remain on the record.
DOMAIN_COMPAT = {
    "open": {"open", "unclassified"},
    "osm": {"osm", "unclassified"},
    "restricted": {"restricted", "unclassified"},
    "unclassified": {"open", "osm", "restricted", "unclassified"},
}

# payload required keys per proposal type
PAYLOAD_REQUIREMENTS = {
    "entity_create": ["entity_class"],
    "entity_retire": ["entity_id", "reason"],
    "assertion_supersede": ["old_assertion_id", "new_assertion"],
    "representation_add": ["entity_id", "attributes"],
    "geometry_add": ["entity_id", "geometry"],
    "relationship_add": ["rel_type", "subject_id", "object_id"],
    "external_id_map": ["namespace", "external_id"],
    "merge_accept": ["entity_ids", "survivor_id", "reason"],
    "split_record": ["entity_id", "parts"],
    "merge_propose": ["entity_ids"],
    "assertion_add": ["subject_type", "subject_id", "predicate"],
}

# proposal types that create/modify canonical objects
CANONICAL_TYPES = set(PAYLOAD_REQUIREMENTS)


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Decision:
    decision: str  # accept | reject | quarantine
    reasons: list[str] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "decision": self.decision,
            "reasons": self.reasons,
            "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail} for c in self.checks],
            "policy_version": POLICY_VERSION,
        }


def _q(conn, sql, params):
    return conn.execute(sql, params).fetchone()


def evaluate(conn: psycopg.Connection, proposal: dict) -> Decision:
    """Run all deterministic checks. Never raises for domain problems —
    failures become reject/quarantine decisions."""
    checks: list[Check] = []
    payload = proposal.get("payload") or {}
    ptype = proposal.get("proposal_type")
    domains = set(proposal.get("licence_domains") or [])

    def chk(name, ok, detail=""):
        checks.append(Check(name, bool(ok), detail))
        return ok

    # 1. known proposal type + payload shape
    chk("known_type", ptype in PAYLOAD_REQUIREMENTS, f"type={ptype}")
    missing = [k for k in PAYLOAD_REQUIREMENTS.get(ptype, []) if k not in payload]
    chk("payload_shape", not missing, f"missing={missing}")

    # 2. licence domains known and non-empty
    unknown = domains - KNOWN_LICENCE_DOMAINS
    chk("licence_domains_known", not unknown and bool(domains),
        f"domains={sorted(domains)} unknown={sorted(unknown)}")

    # 3. internal consistency of domain set (no contradictory mixing claim)
    # e.g. a proposal claiming both 'open' publishable and carrying 'osm'
    # evidence is allowed ONLY if 'osm' stays in the domain set — the set
    # itself is the propagated lineage, so any non-empty known set is
    # internally consistent. Flag empty/unclassified-only as quarantine.
    chk("licence_domains_sufficient",
        bool(domains & {"open", "osm", "restricted"}),
        "at least one substantive domain required")

    # 4. reference integrity
    ref_errors = _check_references(conn, ptype, payload)
    chk("references", not ref_errors, "; ".join(ref_errors[:5]))

    # 5. temporal consistency inside payload
    terr = _check_temporal(payload)
    chk("temporal_consistency", not terr, "; ".join(terr))

    # 6. geometry validity flag where geometry supplied
    gerr = _check_geometry(payload)
    chk("geometry_validity", not gerr, "; ".join(gerr))

    # 7. entity lifecycle transition legality
    lerr = _check_lifecycle(conn, ptype, payload)
    chk("lifecycle_transition", not lerr, "; ".join(lerr))

    # 8. contradiction detection (same namespace+external_id mapped to two
    #    different live entities without conflicted status)
    cerr = _check_mapping_conflicts(conn, ptype, payload)
    chk("mapping_conflicts", not cerr, "; ".join(cerr))

    hard_fail = [c for c in checks if not c.ok and c.name in
                 ("known_type", "payload_shape", "licence_domains_known",
                  "references", "temporal_consistency", "geometry_validity",
                  "lifecycle_transition")]
    soft = [c for c in checks if not c.ok]

    if hard_fail:
        return Decision("reject",
                        [f"{c.name}: {c.detail}" for c in hard_fail], checks)
    if soft:
        # unresolved contradiction / ambiguity -> quarantine, not reject
        return Decision("quarantine",
                        [f"{c.name}: {c.detail}" for c in soft], checks)

    # verdict gate handled by caller (needs verdict rows); policy itself
    # returns 'accept' contingent on verdicts.
    return Decision("accept", [], checks)


# ---------------- individual checks ----------------

def _check_references(conn, ptype, payload) -> list[str]:
    errs = []

    def entity_exists(eid, label="entity_id"):
        if not eid:
            return
        r = _q(conn, "SELECT lifecycle_status FROM entities WHERE entity_id=%s",
               (str(eid),))
        if not r:
            errs.append(f"{label} {eid} not found")
        elif r[0] in ("merged", "split", "retired") :
            errs.append(f"{label} {eid} is {r[0]} (terminal)")

    def assertion_exists(aid):
        r = _q(conn, "SELECT 1 FROM assertions WHERE assertion_id=%s AND superseded_at IS NULL",
               (str(aid),))
        if not r:
            errs.append(f"old_assertion_id {aid} not found or already superseded")

    def source_record_exists(srid):
        r = _q(conn, "SELECT 1 FROM source_records WHERE source_record_id=%s",
               (str(srid),))
        if not r:
            errs.append(f"source_record_id {srid} not found")

    if ptype in ("entity_retire", "representation_add", "geometry_add",
                 "external_id_map", "split_record"):
        entity_exists(payload.get("entity_id"))
    if ptype == "assertion_supersede":
        assertion_exists(payload.get("old_assertion_id"))
        subj = (payload.get("new_assertion") or {}).get("subject_id")
        if subj:
            entity_exists(subj, "new_assertion.subject_id")
    if ptype == "relationship_add":
        entity_exists(payload.get("subject_id"), "subject_id")
        entity_exists(payload.get("object_id"), "object_id")
        rt = payload.get("rel_type")
        if rt and rt not in RELATIONSHIP_TYPES:
            errs.append(f"unknown rel_type {rt}")
        if payload.get("subject_id") and payload.get("object_id") \
                and str(payload["subject_id"]) == str(payload["object_id"]):
            errs.append("self-relationship not allowed")
    if ptype == "merge_accept":
        for eid in payload.get("entity_ids", []):
            entity_exists(eid, "merge entity")
        entity_exists(payload.get("survivor_id"), "survivor_id")
    if ptype == "external_id_map":
        if payload.get("entity_id"):
            entity_exists(payload["entity_id"])
        if payload.get("source_record_id"):
            source_record_exists(payload["source_record_id"])
        if not payload.get("entity_id") and not payload.get("source_record_id"):
            errs.append("external_id_map requires entity_id or source_record_id")
    if ptype == "entity_create":
        eid = payload.get("entity_id")
        if eid:
            r = _q(conn, "SELECT 1 FROM entities WHERE entity_id=%s", (str(eid),))
            if r:
                errs.append(f"entity_id {eid} already exists — IDs are never reused")
    return errs


def _check_temporal(payload) -> list[str]:
    errs = []
    for key in ("valid_from", "valid_to"):
        v = payload.get(key)
        if v is not None and not isinstance(v, str):
            errs.append(f"{key} must be ISO date string")
    vf, vt = payload.get("valid_from"), payload.get("valid_to")
    if vf and vt:
        try:
            if date.fromisoformat(str(vt)) <= date.fromisoformat(str(vf)):
                errs.append("valid_to must be after valid_from")
        except ValueError:
            errs.append("unparseable valid_from/valid_to")
    na = payload.get("new_assertion") or {}
    if ptype_is_assertion(payload) or "new_assertion" in payload:
        vf2, vt2 = na.get("valid_from"), na.get("valid_to")
        if vf2 and vt2:
            try:
                if date.fromisoformat(str(vt2)) <= date.fromisoformat(str(vf2)):
                    errs.append("new_assertion: valid_to must be after valid_from")
            except ValueError:
                errs.append("new_assertion: unparseable valid range")
    return errs


def ptype_is_assertion(payload) -> bool:
    return "predicate" in payload


def _check_geometry(payload) -> list[str]:
    errs = []
    geom = payload.get("geometry")
    if not isinstance(geom, dict):
        return errs
    # geometry payload contract: normalized result fields, not raw input
    validity = geom.get("validity")
    if validity == "invalid_quarantined":
        errs.append("geometry invalid_quarantined — cannot be canonical geometry")
    if geom.get("crs_status") in ("unknown", "quarantined"):
        errs.append(f"geometry crs_status={geom.get('crs_status')} — excluded from canonical use")
    return errs


def _check_lifecycle(conn, ptype, payload) -> list[str]:
    errs = []
    if ptype == "entity_retire":
        r = _q(conn, "SELECT lifecycle_status FROM entities WHERE entity_id=%s",
               (str(payload.get("entity_id")),))
        if r and r[0] != "active":
            errs.append(f"entity already {r[0]}; only active entities can retire")
    if ptype == "merge_accept":
        ids_ = [str(e) for e in payload.get("entity_ids", [])]
        surv = str(payload.get("survivor_id"))
        if len(set(ids_)) != len(ids_):
            errs.append("duplicate entity in merge set")
        if surv not in ids_:
            errs.append("survivor_id must be one of entity_ids")
        rows = conn.execute(
            "SELECT entity_id, lifecycle_status FROM entities WHERE entity_id = ANY(%s)",
            (ids_,),
        ).fetchall()
        bad = [str(r[0]) for r in rows if r[1] != "active"]
        if bad:
            errs.append(f"merge participants not active: {bad}")
        if len(rows) != len(set(ids_)):
            errs.append("one or more merge entities missing")
    if ptype == "split_record":
        r = _q(conn, "SELECT lifecycle_status FROM entities WHERE entity_id=%s",
               (str(payload.get("entity_id")),))
        if r and r[0] != "active":
            errs.append(f"entity already {r[0]}; only active entities can split")
    return errs


def _check_mapping_conflicts(conn, ptype, payload) -> list[str]:
    errs = []
    if ptype != "external_id_map":
        return errs
    ns, eid = payload.get("namespace"), payload.get("external_id")
    target = payload.get("entity_id")
    rows = conn.execute(
        "SELECT entity_id, status FROM external_identifier_mappings"
        " WHERE namespace=%s AND external_id=%s AND superseded_at IS NULL",
        (ns, eid),
    ).fetchall()
    confirmed_elsewhere = [
        str(r[0]) for r in rows
        if r[1] == "confirmed" and r[0] and str(r[0]) != str(target or "")
    ]
    if confirmed_elsewhere:
        errs.append(
            f"{ns}:{eid} already confirmed to different entity/entities "
            f"{confirmed_elsewhere} — resolving requires explicit proposal"
        )
    return errs
