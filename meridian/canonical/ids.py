"""Identifier strategy per ADR-0002.

Internal IDs: UUIDv7 (RFC 9562) — time-ordered, opaque, never reused.
Public IDs: ``mer:entity/<uuid>`` — derived, never the authority.
"""
from __future__ import annotations

import secrets
import time
import uuid


def uuid7(now_ms: int | None = None) -> uuid.UUID:
    """Generate a UUIDv7. Monotonicity within a millisecond is random-tail
    based (acceptable per RFC 9562 §6.2 method 1 variant); callers needing
    strict ordering must serialize on a shared clock."""
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    if not 0 <= ts < 1 << 48:
        raise ValueError("timestamp out of UUIDv7 range")
    b = bytearray(16)
    b[0:6] = ts.to_bytes(6, "big")
    b[6] = 0x70 | secrets.randbelow(16)
    b[7] = secrets.randbelow(256)
    b[8] = 0x80 | secrets.randbelow(64)
    b[9:16] = secrets.token_bytes(7)
    return uuid.UUID(bytes=bytes(b))


def new_entity_id() -> uuid.UUID:
    return uuid7()


def public_id(entity_id: uuid.UUID) -> str:
    return f"mer:entity/{entity_id}"


def is_public_id(value: str) -> bool:
    return value.startswith("mer:entity/") and _valid_uuid_tail(value[len("mer:entity/"):])


def _valid_uuid_tail(tail: str) -> bool:
    try:
        uuid.UUID(tail)
        return True
    except (ValueError, AttributeError):
        return False


def resolve_public_id(value: str) -> uuid.UUID | None:
    """Return internal UUID for a public id, else None."""
    if not is_public_id(value):
        return None
    return uuid.UUID(value[len("mer:entity/"):])


def is_uuid(value) -> bool:
    if isinstance(value, uuid.UUID):
        return True
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, AttributeError):
        return False


# ---------- validation helpers for API boundaries ----------
VALID_ENTITY_CLASSES = {
    "country", "first_order_admin", "city", "town", "village",
    "neighbourhood", "landuse", "waterbody", "waterway", "poi",
    "building", "road", "natural_feature", "boundary", "place",
}

ENTITY_LIFECYCLE = {"active", "retired", "merged", "split", "disputed"}

RELATIONSHIP_TYPES = {
    "same_as", "possibly_same_as", "candidate_match", "part_of",
    "contains", "administers", "located_in", "crosses", "overlaps",
    "derived_from", "merged_into", "split_from", "succeeded_by",
    "precedes", "succeeds",
}

PROPOSAL_TYPES = {
    "entity_create", "entity_retire", "assertion_add", "assertion_supersede",
    "representation_add", "geometry_add", "relationship_add",
    "external_id_map", "merge_propose", "merge_accept", "split_record",
}

POLICY_VERSION = "policy/1.1"
SCHEMA_VERSION = "1.0"
