"""Road edge directionality model — completeness without invention.

Values (canonical strings stored on edges):

- ``yes``      — forward-only (from→to)
- ``reverse``  — reverse-only (to→from)
- ``no``       — explicitly bidirectional in the source
- ``unknown``  — source has no direction field (e.g. TIGER)

Routing may traverse ``unknown`` both ways only as an **exploratory
assumption** (see ``RoutingGraph`` / response warnings). That is not the
same as asserting ``no``. Downstream QC (SCC, degrees, completeness
reports) must keep the distinction.

This module never invents direction from geometry or heuristics.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

# Source-asserted values.
ASSERTED = frozenset({"yes", "reverse", "no"})
# Includes exploratory gap.
KNOWN = ASSERTED | frozenset({"unknown"})

# How the offline/online engines expand each value into travel dirs.
# Kept here so completeness tooling and engines share one table.
TRAVERSAL = {
    "yes": ("f",),
    "reverse": ("b",),
    "no": ("f", "b"),
    "unknown": ("f", "b"),  # exploratory — disclose; not verified two-way
}

# Confidence labels for reporting (not scores invented per edge).
CONFIDENCE = {
    "yes": "source_asserted",
    "reverse": "source_asserted",
    "no": "source_asserted",
    "unknown": "source_missing",
}


def normalize_oneway(raw) -> str:
    """Map free-form source tokens to the canonical four-value set.

    Unknown / empty / unrecognized → ``unknown`` (never invent ``no``).
    """
    if raw is None:
        return "unknown"
    s = str(raw).strip().lower()
    if s in ("yes", "true", "1", "forward", "ft"):
        return "yes"
    if s in ("reverse", "-1", "tf", "to-from", "to_from"):
        return "reverse"
    if s in ("no", "false", "0", "both", "two-way", "twoway", "bidirectional"):
        return "no"
    if s in ("unknown", "", "null", "none", "nan"):
        return "unknown"
    return "unknown"


def traversal_dirs(oneway: str) -> tuple[str, ...]:
    """Allowed travel dirs for routing expansion."""
    return TRAVERSAL.get(normalize_oneway(oneway), TRAVERSAL["unknown"])


def is_source_asserted(oneway: str) -> bool:
    return normalize_oneway(oneway) in ASSERTED


def is_exploratory_both_ways(oneway: str) -> bool:
    """True when both-way traversal is an assumption, not source truth."""
    return normalize_oneway(oneway) == "unknown"


def edge_direction_record(edge: Mapping, *, source: str | None = None) -> dict:
    """Structured directionality record for one edge (reporting / packages)."""
    ow = normalize_oneway(edge.get("oneway"))
    return {
        "edge_id": edge.get("edge_id"),
        "oneway": ow,
        "confidence": CONFIDENCE[ow],
        "traversal": list(traversal_dirs(ow)),
        "exploratory_both_ways": ow == "unknown",
        "source": source or edge.get("licence_domain") or edge.get("source"),
    }


def summarize_edges(edges: Iterable[Mapping], *, source: str | None = None) -> dict:
    """Aggregate directionality completeness for a graph / package."""
    counts: Counter[str] = Counter()
    exploratory = 0
    asserted = 0
    n = 0
    for e in edges:
        ow = normalize_oneway(e.get("oneway"))
        counts[ow] += 1
        n += 1
        if ow == "unknown":
            exploratory += 1
        else:
            asserted += 1
    completeness = (asserted / n) if n else 1.0
    return {
        "edge_count": n,
        "counts": {
            "yes": counts.get("yes", 0),
            "reverse": counts.get("reverse", 0),
            "no": counts.get("no", 0),
            "unknown": counts.get("unknown", 0),
        },
        "asserted_edges": asserted,
        "exploratory_both_ways_edges": exploratory,
        "directionality_completeness": round(completeness, 6),
        "all_unknown": n > 0 and exploratory == n,
        "source_hint": source,
        "notes": (
            "unknown edges are routed both ways as an exploratory assumption; "
            "not equivalent to source-asserted bidirectional (oneway=no)"
            if exploratory
            else "all edges carry source-asserted directionality"
        ),
    }


def mrgbin_oneway_u8(oneway: str) -> int:
    """MRGBIN01 byte: 0=no/unknown (both arcs), 1=forward, 2=reverse.

    Format cannot yet distinguish ``no`` from ``unknown`` — both encode
    as 0. Prefer retaining string oneway in package JSON for completeness
    reporting until MRGBIN02 (if justified).
    """
    ow = normalize_oneway(oneway)
    if ow == "yes":
        return 1
    if ow == "reverse":
        return 2
    return 0


def admission_rules() -> dict:
    """Explicit directionality admission rules (policy contract).

    Does not invent directionality. Callers must not map ``unknown`` to
    asserted ``no`` for sources where that distinction matters.
    """
    return {
        "allowed_values": sorted(KNOWN),
        "asserted_values": sorted(ASSERTED),
        "rules": [
            {
                "id": "preserve_unknown",
                "rule": "Missing/unrecognized source fields normalize to unknown",
                "forbidden": "silently writing oneway=no for unknown sources",
            },
            {
                "id": "exploratory_both_ways_disclosure",
                "rule": (
                    "unknown may be traversed both ways only as exploratory "
                    "routing with response/QC disclosure"
                ),
                "forbidden": "claiming verified bidirectional from unknown",
            },
            {
                "id": "mrgbin01_encoding_loss",
                "rule": (
                    "MRGBIN01 u8 collapses no and unknown to 0; retain string "
                    "oneway in package JSON for completeness"
                ),
                "forbidden": "treating MRGBIN01 byte 0 as asserted no",
            },
            {
                "id": "no_geometry_invention",
                "rule": "Never infer yes/reverse from geometry alone",
                "forbidden": "digitization-relative direction without source field",
            },
            {
                "id": "cross_source_isolation",
                "rule": (
                    "evaluation_only sources (e.g. OSM) must not supply "
                    "asserted oneway into open-product graphs"
                ),
                "forbidden": "merging ODbL oneway into public-domain product",
            },
        ],
        "note": "Policy contract — not an admission of any second road source.",
    }


def assert_admission_safe(edges: Iterable[Mapping], *,
                          source: str | None = None) -> dict:
    """Fail closed when a caller tried to assert ``no`` without source truth.

    Detects edges that still carry a ``directionality_source`` / provenance
    marker of ``unknown`` / ``missing`` while ``oneway`` was forced to
    ``no``. Pure reporting — does not mutate edges.
    """
    violations = []
    n = 0
    for i, e in enumerate(edges):
        if not isinstance(e, Mapping):
            continue
        n += 1
        ow = normalize_oneway(e.get("oneway"))
        prov = str(
            e.get("directionality_source")
            or e.get("oneway_provenance")
            or e.get("direction_provenance")
            or ""
        ).lower()
        if ow == "no" and prov in ("unknown", "missing", "invented", "assumed"):
            violations.append({
                "index": i,
                "edge_id": e.get("id") or e.get("edge_id"),
                "oneway": ow,
                "provenance": prov,
            })
    return {
        "ok": len(violations) == 0,
        "edge_count": n,
        "violation_count": len(violations),
        "violations": violations[:50],
        "source_hint": source,
        "rules": admission_rules()["rules"],
        "note": (
            "Fail-closed check for invented bidirectional assertions; "
            "absent provenance fields are not treated as violations."
        ),
    }
