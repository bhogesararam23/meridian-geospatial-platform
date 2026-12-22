"""Deterministic proposal policy engine (policy/1.1).

Checks run in fixed order; every check result is recorded so the decision
is reproducible. Accept requires: all checks pass AND >=1 'pass' verdict
from a verifier other than the proposing agent. Agent agreement alone is
never proof. Quarantine is used for unresolved contradictions, licence
domain mismatches, or ambiguity — it is a proposal outcome, not an entity
lifecycle state.

policy/1.1 changes vs 1.0 (adversarial review remediation):
- licence domains aligned to ADR-0008 vocabulary + 'unclassified'
- evidence-domain compatibility check (licence laundering gate)
- entity_class vocabulary, UUIDv7 entity_id, non-empty split/merge sets
- reference checks for assertion_add, representation geometry_version_id
- real geometry normalization check for geometry_add
- validity-window-aware mapping conflict detection
- independent per-bound temporal validation
"""
from __future__ import annotations

import uuid as _uuid
from dataclasses import dataclass, field
from datetime import date

import psycopg

from .ids import POLICY_VERSION, RELATIONSHIP_TYPES, VALID_ENTITY_CLASSES
from .geometry import GeometryInput, normalize_geometry

# ADR-0008 domains + 'unclassified' for not-yet-classified evidence.
KNOWN_LICENCE_DOMAINS = {
    "open", "sharealike", "osm", "restricted", "original", "unclassified",
}
SUBSTANTIVE_DOMAINS = KNOWN_LICENCE_DOMAINS - {"unclassified"}

# Which domains may legitimately co-exist on one derived record.
# 'unclassified' is wildcard-compatible (it asserts nothing restrictive).
DOMAIN_COMPAT = {
    "open": {"open", "unclassified"},
    "sharealike": {"sharealike", "osm", "unclassified"},
    "osm": {"osm", "unclassified"},
    "restricted": {"restricted", "unclassified"},
    "original": {"original", "unclassified"},
    "unclassified": set(KNOWN_LICENCE_DOMAINS),
}

ASSERTION_SUBJECT_TYPES = {"entity", "source_record", "external_id"}

# payload required keys per proposal type
PAYLOAD_REQUIREMENTS = {
    "entity_create": ["entity_class"],
    "entity_retire": ["entity_id", "reason"],
    "assertion_supersede": ["old_assertion_id", "new_assertion"],
    "assertion_add": ["subject_type", "subject_id", "predicate"],
    "representation_add": ["entity_id", "attributes"],
    "geometry_add": ["entity_id", "geometry"],
    "relationship_add": ["rel_type", "subject_id", "object_id"],
    "external_id_map": ["namespace", "external_id"],
    "merge_accept": ["entity_ids", "survivor_id", "reason"],
    "split_record": ["entity_id", "parts"],
    "merge_propose": ["entity_ids"],
}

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
    """Run all deterministic checks. Domain problems become decisions,
    never exceptions."""
    checks: list[Check] = []
    payload = proposal.get("payload") or {}
    ptype = proposal.get("proposal_type")
    domains = set(proposal.get("licence_domains") or [])

    def chk(name, ok, detail=""):
        checks.append(Check(name, bool(ok), detail))
        return ok

    chk("known_type", ptype in PAYLOAD_REQUIREMENTS, f"type={ptype}")
    missing = [k for k in PAYLOAD_REQUIREMENTS.get(ptype, []) if k not in payload]
    chk("payload_shape", not missing, f"missing={missing}")

    unknown = domains - KNOWN_LICENCE_DOMAINS
    chk("licence_domains_known", not unknown and bool(domains),
        f"domains={sorted(domains)} unknown={sorted(unknown)}")
    chk("licence_domains_sufficient",
        bool(domains & SUBSTANTIVE_DOMAINS),
        "at least one substantive domain required")

    ref_errors = _check_references(conn, ptype, payload)
    chk("references", not ref_errors, "; ".join(ref_errors[:6]))

    terr = _check_temporal(payload)
    chk("temporal_consistency", not terr, "; ".join(terr))

    gerr = _check_geometry(conn, ptype, payload)
    chk("geometry_validity", not gerr, "; ".join(gerr))

    lerr = _check_lifecycle(conn, ptype, payload)
    chk("lifecycle_transition", not lerr, "; ".join(lerr))

    cerr = _check_mapping_conflicts(conn, ptype, payload)
    chk("mapping_conflicts", not cerr, "; ".join(cerr))

    derr = _check_domain_evidence(conn, ptype, payload, domains)
    chk("domain_evidence_compat", not derr, "; ".join(derr))

    hard_fail = [c for c in checks if not c.ok and c.name in
                 ("known_type", "payload_shape", "licence_domains_known",
                  "references", "temporal_consistency", "geometry_validity",
                  "lifecycle_transition")]
    soft = [c for c in checks if not c.ok]

    if hard_fail:
        return Decision("reject",
                        [f"{c.name}: {c.detail}" for c in hard_fail], checks)
    if soft:
        return Decision("quarantine",
                        [f"{c.name}: {c.detail}" for c in soft], checks)
    return Decision("accept", [], checks)


# ---------------- individual checks ----------------

def _entity_row(conn, eid):
    return _q(conn, "SELECT lifecycle_status, entity_class, licence_domains"
                   " FROM entities WHERE entity_id=%s", (str(eid),))


def _check_references(conn, ptype, payload) -> list[str]:
    errs: list[str] = []

    def entity_exists(eid, label="entity_id", require_active=True):
        if eid is None or eid == "":
            errs.append(f"{label} is required")
            return None
        r = _entity_row(conn, eid)
        if not r:
            errs.append(f"{label} {eid} not found")
            return None
        if require_active and r[0] in ("merged", "split", "retired"):
            errs.append(f"{label} {eid} is {r[0]} (terminal)")
        return r

    def assertion_exists(aid):
        r = _q(conn, "SELECT 1 FROM assertions WHERE assertion_id=%s"
                      " AND superseded_at IS NULL", (str(aid),))
        if not r:
            errs.append(f"old_assertion_id {aid} not found or already superseded")

    def source_record_exists(srid):
        r = _q(conn, "SELECT 1 FROM source_records WHERE source_record_id=%s",
               (str(srid),))
        if not r:
            errs.append(f"source_record_id {srid} not found")

    if ptype == "entity_create":
        eid = payload.get("entity_id")
        if eid:
            r = _q(conn, "SELECT 1 FROM entities WHERE entity_id=%s", (str(eid),))
            if r:
                errs.append(f"entity_id {eid} already exists — IDs never reused")
            else:
                try:
                    if _uuid.UUID(str(eid)).version != 7:
                        errs.append("entity_id must be UUIDv7 (ADR-0002)")
                except (ValueError, AttributeError):
                    errs.append("entity_id is not a valid UUID")
        ec = payload.get("entity_class")
        if ec and ec not in VALID_ENTITY_CLASSES:
            errs.append(f"unknown entity_class {ec!r}")
        srid = payload.get("source_record_id")
        if srid:
            source_record_exists(srid)
        if not srid and not (payload.get("attributes") or {}):
            errs.append(
                "entity_create requires evidence: source_record_id or "
                "non-empty attributes")

    elif ptype == "entity_retire":
        entity_exists(payload.get("entity_id"))

    elif ptype == "assertion_supersede":
        assertion_exists(payload.get("old_assertion_id"))
        na = payload.get("new_assertion") or {}
        st = na.get("subject_type", "entity")
        sid = na.get("subject_id")
        if st not in ASSERTION_SUBJECT_TYPES:
            errs.append(f"new_assertion.subject_type {st!r} invalid")
        elif st == "entity" and sid:
            entity_exists(sid, "new_assertion.subject_id")

    elif ptype == "assertion_add":
        st = payload.get("subject_type")
        sid = payload.get("subject_id")
        if st not in ASSERTION_SUBJECT_TYPES:
            errs.append(f"subject_type {st!r} invalid")
        elif st == "entity":
            entity_exists(sid, "subject_id")
        elif st == "source_record":
            if not _q(conn, "SELECT 1 FROM source_records WHERE source_record_id=%s",
                      (str(sid),)):
                errs.append(f"subject_id {sid} not a known source_record")

    elif ptype == "representation_add":
        er = entity_exists(payload.get("entity_id"))
        gvid = payload.get("geometry_version_id")
        if gvid:
            r = _q(conn, "SELECT entity_id, validity, crs_status, superseded_at"
                          " FROM geometry_versions WHERE geometry_version_id=%s",
                   (str(gvid),))
            if not r:
                errs.append(f"geometry_version_id {gvid} not found")
            else:
                if r[3] is not None:
                    errs.append("geometry_version is superseded")
                if r[1] == "invalid_quarantined":
                    errs.append("geometry_version is invalid_quarantined")
                if r[2] in ("unknown", "quarantined"):
                    errs.append(f"geometry_version crs_status={r[2]}")
                if er and r[0] and str(r[0]) != str(payload["entity_id"]):
                    errs.append("geometry_version belongs to a different entity")
        for aid in payload.get("assertion_ids") or []:
            r = _q(conn, "SELECT 1 FROM assertions WHERE assertion_id=%s",
                   (str(aid),))
            if not r:
                errs.append(f"assertion_ids entry {aid} not found")

    elif ptype == "geometry_add":
        entity_exists(payload.get("entity_id"))
        pvid = (payload.get("geometry") or {}).get("parent_version_id")
        if pvid:
            r = _q(conn, "SELECT entity_id FROM geometry_versions"
                          " WHERE geometry_version_id=%s", (str(pvid),))
            if not r:
                errs.append(f"parent_version_id {pvid} not found")
            elif payload.get("entity_id") and str(r[0]) != str(payload["entity_id"]):
                errs.append("parent_version_id belongs to a different entity")

    elif ptype == "relationship_add":
        entity_exists(payload.get("subject_id"), "subject_id")
        entity_exists(payload.get("object_id"), "object_id")
        rt = payload.get("rel_type")
        if rt and rt not in RELATIONSHIP_TYPES:
            errs.append(f"unknown rel_type {rt}")
        if payload.get("subject_id") and payload.get("object_id") \
                and str(payload["subject_id"]) == str(payload["object_id"]):
            errs.append("self-relationship not allowed")

    elif ptype == "merge_accept":
        ids_ = payload.get("entity_ids") or []
        surv = payload.get("survivor_id")
        if len(set(map(str, ids_))) < 2:
            errs.append("merge_accept requires at least 2 distinct entities")
        for eid in ids_:
            entity_exists(eid, "merge entity")
        entity_exists(surv, "survivor_id")
        if surv and str(surv) not in {str(e) for e in ids_}:
            errs.append("survivor_id must be one of entity_ids")

    elif ptype == "split_record":
        entity_exists(payload.get("entity_id"))
        parts = payload.get("parts") or []
        if len(parts) < 2:
            errs.append("split_record requires at least 2 parts")
        for i, part in enumerate(parts):
            ec = part.get("entity_class")
            if ec and ec not in VALID_ENTITY_CLASSES:
                errs.append(f"parts[{i}].entity_class {ec!r} invalid")

    elif ptype == "merge_propose":
        ids_ = payload.get("entity_ids") or []
        if len(set(map(str, ids_))) < 2:
            errs.append("merge_propose requires at least 2 distinct entities")
        for eid in ids_:
            entity_exists(eid, "merge_propose entity")

    elif ptype == "external_id_map":
        if payload.get("entity_id"):
            entity_exists(payload["entity_id"])
        if payload.get("source_record_id"):
            source_record_exists(payload["source_record_id"])
        if not payload.get("entity_id") and not payload.get("source_record_id"):
            errs.append("external_id_map requires entity_id or source_record_id")

    return errs


def _check_temporal(payload) -> list[str]:
    errs: list[str] = []

    def parse_bound(key, container):
        v = container.get(key)
        if v is None:
            return None
        if not isinstance(v, str):
            errs.append(f"{key} must be ISO date string")
            return None
        try:
            return date.fromisoformat(v)
        except ValueError:
            errs.append(f"{key}={v!r} is not a valid ISO date")
            return None

    vf = parse_bound("valid_from", payload)
    vt = parse_bound("valid_to", payload)
    if vf and vt and vt <= vf:
        errs.append("valid_to must be after valid_from")
    na = payload.get("new_assertion")
    if isinstance(na, dict):
        vf2 = parse_bound("valid_from", na)
        vt2 = parse_bound("valid_to", na)
        if vf2 and vt2 and vt2 <= vf2:
            errs.append("new_assertion: valid_to must be after valid_from")
    return errs


def _check_geometry(conn, ptype, payload) -> list[str]:
    errs: list[str] = []
    if ptype == "entity_create" and payload.get("geometry"):
        # entity_create may carry inline geometry (mapped source records)
        payload = {"geometry": payload["geometry"]}
        ptype = "geometry_add"
    if ptype != "geometry_add":
        return errs
    g = payload.get("geometry") or {}
    # If caller supplies already-normalized fields, check them; otherwise
    # run the real normalization boundary on the raw payload.
    if "validity" in g or "crs_status" in g:
        if g.get("validity") == "invalid_quarantined":
            errs.append("geometry invalid_quarantined — cannot be canonical")
        if g.get("crs_status") in ("unknown", "quarantined"):
            errs.append(f"geometry crs_status={g.get('crs_status')}")
        return errs
    inner = g.get("payload")
    if inner is None:
        return errs
    try:
        norm = normalize_geometry(GeometryInput(
            payload=inner,
            payload_format=g.get("payload_format", "geojson"),
            source_crs=g.get("source_crs"),
            axis_order=g.get("axis_order"),
            height_type=g.get("height_type", "unknown")))
    except Exception as exc:  # noqa: BLE001
        return [f"geometry normalization error: {exc}"]
    if norm.validity == "invalid_quarantined":
        errs.append(f"geometry invalid: {norm.validity_detail}")
    if norm.crs_status in ("unknown", "quarantined"):
        errs.append(f"geometry crs_status={norm.crs_status}")
    return errs


def _check_lifecycle(conn, ptype, payload) -> list[str]:
    errs: list[str] = []
    if ptype == "entity_retire":
        r = _entity_row(conn, payload.get("entity_id"))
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
        # NOTE: cross-domain merges are permitted — apply unions ALL
        # participant licence domains onto the survivor, so restrictive
        # lineage (osm/restricted) is preserved rather than laundered.
        # DOMAIN_COMPAT governs what a single derived record may claim,
        # not whether entities with different provenance may be merged.
    if ptype == "split_record":
        r = _entity_row(conn, payload.get("entity_id"))
        if r and r[0] != "active":
            errs.append(f"entity already {r[0]}; only active entities can split")
    return errs


def _windows_overlap(a_from, a_to, b_from, b_to) -> bool:
    """Half-open [) overlap with NULL = open."""
    a_start = a_from or date.min
    a_end = a_to or date.max
    b_start = b_from or date.min
    b_end = b_to or date.max
    return a_start < b_end and b_start < a_end


def _check_mapping_conflicts(conn, ptype, payload) -> list[str]:
    errs: list[str] = []
    if ptype != "external_id_map":
        return errs
    ns, eid = payload.get("namespace"), payload.get("external_id")
    target = payload.get("entity_id")
    new_vf = payload.get("valid_from")
    new_vt = payload.get("valid_to")
    try:
        new_vf = date.fromisoformat(new_vf) if new_vf else None
        new_vt = date.fromisoformat(new_vt) if new_vt else None
    except ValueError:
        return errs  # temporal check already flags
    rows = conn.execute(
        "SELECT entity_id, status, valid_from, valid_to FROM"
        " external_identifier_mappings"
        " WHERE namespace=%s AND external_id=%s AND superseded_at IS NULL",
        (ns, eid),
    ).fetchall()
    conflicts = []
    for r in rows:
        if r[1] != "confirmed" or not r[0] or str(r[0]) == str(target or ""):
            continue
        if _windows_overlap(new_vf, new_vt, r[2], r[3]):
            conflicts.append(str(r[0]))
    if conflicts:
        errs.append(
            f"{ns}:{eid} already confirmed to different entity/entities "
            f"{conflicts} over an overlapping validity window")
    return errs


def _check_domain_evidence(conn, ptype, payload, proposal_domains: set) -> list[str]:
    """Licence-domain laundering gate.

    Collect licence domains of directly referenced evidence (entities,
    source records). If evidence carries a domain disjoint from the
    proposal's declared domains, the claim is domain-incompatible ->
    quarantine. Union-at-apply still preserves every domain; this check
    catches *claims* that pretend evidence doesn't exist.
    """
    evidence_domains: set[str] = set()

    def add_entity_domains(eid):
        try:
            _uuid.UUID(str(eid))
        except (ValueError, AttributeError):
            return  # malformed id is the references check's problem
        r = _entity_row(conn, eid)
        if r:
            evidence_domains.update(r[2] or [])

    def add_sr_domain(srid):
        r = _q(conn, "SELECT licence_domain FROM source_records"
                      " WHERE source_record_id=%s", (str(srid),))
        if r and r[0]:
            evidence_domains.add(r[0])

    for key in ("entity_id", "survivor_id"):
        if payload.get(key):
            add_entity_domains(payload[key])
    for eid in payload.get("entity_ids") or []:
        add_entity_domains(eid)
    for eid in (payload.get("subject_id"), payload.get("object_id")):
        if eid and (payload.get("subject_type") == "entity"
                    or ptype in ("relationship_add",)):
            add_entity_domains(eid)
    if payload.get("source_record_id"):
        add_sr_domain(payload["source_record_id"])
    na = payload.get("new_assertion") or {}
    if na.get("subject_type") == "entity" and na.get("subject_id"):
        add_entity_domains(na["subject_id"])
    if ptype == "assertion_add" and payload.get("subject_type") == "entity" \
            and payload.get("subject_id"):
        add_entity_domains(payload["subject_id"])
    if ptype == "assertion_supersede":
        r = _q(conn, "SELECT licence_domains FROM assertions WHERE assertion_id=%s",
               (str(payload.get("old_assertion_id")),))
        if r:
            evidence_domains.update(r[0] or [])

    if not evidence_domains:
        return []
    # disjoint = laundering attempt (e.g. osm evidence claimed as open-only)
    if evidence_domains.isdisjoint(proposal_domains):
        return [f"evidence domains {sorted(evidence_domains)} disjoint from "
                f"proposal domains {sorted(proposal_domains)}"]
    # over-claim: a proposal may not assert a substantive licence domain
    # that none of its evidence carries (e.g. adding 'open' to an
    # osm-derived record). 'unclassified' asserts nothing and is exempt;
    # under-claiming is safe because apply() unions evidence domains.
    unsupported = (proposal_domains - evidence_domains
                   - {"unclassified"})
    if unsupported:
        return [f"proposal claims domains {sorted(unsupported)} with no "
                f"supporting evidence (evidence: "
                f"{sorted(evidence_domains)})"]
    return []
