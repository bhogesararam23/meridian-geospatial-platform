"""Turn-restriction structural QC (no invented restrictions).

Validates that restriction records reference known edges/nodes and use
recognisable kind vocabulary. Missing fields are reported — never filled.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

KNOWN_KINDS = frozenset({
    "no_left_turn", "no_right_turn", "no_straight_on", "no_u_turn",
    "only_left_turn", "only_right_turn", "only_straight_on",
})


def validate_restrictions(
        restrictions: Sequence[Mapping],
        *,
        edge_ids: Iterable | None = None,
        node_ids: Iterable | None = None,
) -> dict:
    edge_set = set(edge_ids) if edge_ids is not None else None
    node_set = set(node_ids) if node_ids is not None else None
    n = len(restrictions)
    missing_fields = 0
    unknown_kind = 0
    bad_edge_ref = 0
    bad_node_ref = 0
    samples: dict[str, list] = {
        "missing_fields": [], "unknown_kind": [],
        "bad_edge_ref": [], "bad_node_ref": [],
    }

    def sample(kind: str, rid) -> None:
        if len(samples[kind]) < 5:
            samples[kind].append(rid)

    for i, r in enumerate(restrictions):
        if not isinstance(r, Mapping):
            missing_fields += 1
            sample("missing_fields", i)
            continue
        rid = r.get("restriction_id", r.get("id", i))
        via = r.get("via_node", r.get("node_id"))
        inn = r.get("in_edge_id", r.get("from_edge"))
        out = r.get("out_edge_id", r.get("to_edge"))
        kind = r.get("kind", r.get("restriction"))
        if via is None or inn is None or out is None or not kind:
            missing_fields += 1
            sample("missing_fields", rid)
            continue
        ks = str(kind).strip().lower()
        if ks not in KNOWN_KINDS:
            unknown_kind += 1
            sample("unknown_kind", rid)
        if edge_set is not None and (inn not in edge_set or out not in edge_set):
            bad_edge_ref += 1
            sample("bad_edge_ref", rid)
        if node_set is not None and via not in node_set:
            bad_node_ref += 1
            sample("bad_node_ref", rid)

    issues = missing_fields + unknown_kind + bad_edge_ref + bad_node_ref
    return {
        "ok": issues == 0,
        "restriction_count": n,
        "missing_fields": missing_fields,
        "unknown_kind": unknown_kind,
        "bad_edge_ref": bad_edge_ref,
        "bad_node_ref": bad_node_ref,
        "issue_count": issues,
        "samples": samples,
        "known_kinds": sorted(KNOWN_KINDS),
    }
