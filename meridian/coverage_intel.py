"""Coverage intelligence summaries — read-only aggregation helpers.

Answers high-level questions about which layers/scopes have usable
data without inventing geographic completeness. Relies on existing
coverage cell / generation tables; does not replace XYZ cell IDs.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping
from datetime import UTC


def summarize_layer_rows(rows: list[Mapping[str, Any]]) -> dict:
    """Aggregate coverage layer inventory rows.

    Expected keys (best-effort): ``layer``, ``scope``, ``cell_count``,
    ``entity_count``, ``source_dataset_id``, ``updated_at``, ``licence_domain``.
    Missing fields become null; never fabricate counts.
    """
    by_layer: dict[str, dict] = {}
    total_cells = 0
    total_entities = 0
    sources: set[str] = set()
    licences: set[str] = set()
    for r in rows:
        if not isinstance(r, Mapping):
            continue
        layer = str(r.get("layer") or r.get("layer_id") or "unknown")
        scope = str(r.get("scope") or "default")
        key = f"{layer}:{scope}"
        cells = r.get("cell_count")
        ents = r.get("entity_count")
        try:
            cells_n = int(cells) if cells is not None else 0
        except (TypeError, ValueError):
            cells_n = 0
        try:
            ents_n = int(ents) if ents is not None else 0
        except (TypeError, ValueError):
            ents_n = 0
        total_cells += cells_n
        total_entities += ents_n
        src = r.get("source_dataset_id")
        if isinstance(src, str) and src:
            sources.add(src)
        lic = r.get("licence_domain")
        if isinstance(lic, str) and lic:
            licences.add(lic)
        slot = by_layer.setdefault(key, {
            "layer": layer,
            "scope": scope,
            "cell_count": 0,
            "entity_count": 0,
            "sources": set(),
            "licences": set(),
            "updated_at": None,
        })
        slot["cell_count"] += cells_n
        slot["entity_count"] += ents_n
        if isinstance(src, str) and src:
            slot["sources"].add(src)
        if isinstance(lic, str) and lic:
            slot["licences"].add(lic)
        upd = r.get("updated_at")
        if upd and (slot["updated_at"] is None or str(upd) > str(slot["updated_at"])):
            slot["updated_at"] = upd

    layers_out = []
    for slot in sorted(by_layer.values(), key=lambda s: (s["layer"], s["scope"])):
        layers_out.append({
            "layer": slot["layer"],
            "scope": slot["scope"],
            "cell_count": slot["cell_count"],
            "entity_count": slot["entity_count"],
            "sources": sorted(slot["sources"]),
            "licences": sorted(slot["licences"]),
            "updated_at": slot["updated_at"],
            "usable": slot["cell_count"] > 0 or slot["entity_count"] > 0,
        })
    return {
        "layer_count": len(layers_out),
        "total_cell_count": total_cells,
        "total_entity_count": total_entities,
        "sources": sorted(sources),
        "licences": sorted(licences),
        "layers": layers_out,
        "incomplete_layers": [
            x["layer"] + ":" + x["scope"] for x in layers_out if not x["usable"]
        ],
    }


def answer_coverage_questions(
        layer_summary: Mapping[str, Any] | None,
        *,
        directionality: Mapping[str, Any] | None = None,
        attribute_conflicts: Mapping[str, Any] | None = None,
        freshness: Mapping[str, Any] | None = None,
        soft_mode: Mapping[str, Any] | None = None,
        soft_mode_rights: Mapping[str, Any] | None = None,
        spatial_subscriptions: Mapping[str, Any] | None = None,
        source_overlaps: Mapping[str, Any] | None = None,
        feature_gaps: Mapping[str, Any] | None = None,
        package_structure: Mapping[str, Any] | None = None,
) -> dict:
    """High-level Q&A over coverage + directionality summaries.

    Does not invent geographic completeness beyond provided rows.
    Optional ``attribute_conflicts`` from ``match.conflicts``,
    ``freshness`` from ``freshness_report``, ``soft_mode`` from
    ``routing.soft_mode_sources.soft_mode_coverage_gaps``,
    ``soft_mode_rights`` from ``rights_review_checklist``,
    ``spatial_subscriptions`` from ``spatial_subscriptions.overlap_report``,
    ``source_overlaps`` from ``source_overlap_report``,
    ``feature_gaps`` from ``expected_feature_gaps``, and
    ``package_structure`` from ``package.verify_structure`` are folded
    when provided.
    """
    layers = (layer_summary or {}).get("layers") or []
    usable = [x for x in layers if x.get("usable")]
    incomplete = (layer_summary or {}).get("incomplete_layers") or []
    gap = routing_directionality_gap(directionality)
    conflicts = attribute_conflicts if isinstance(attribute_conflicts, Mapping) else {}
    fresh = freshness if isinstance(freshness, Mapping) else {}
    soft = soft_mode if isinstance(soft_mode, Mapping) else {}
    missing_soft = list(soft.get("missing_fields") or [])
    rights = soft_mode_rights if isinstance(soft_mode_rights, Mapping) else {}
    subs = spatial_subscriptions if isinstance(spatial_subscriptions, Mapping) else {}
    overlaps = source_overlaps if isinstance(source_overlaps, Mapping) else {}
    gaps = feature_gaps if isinstance(feature_gaps, Mapping) else {}
    struct = package_structure_gap(package_structure)
    return {
        "regions_with_usable_data": [
            f"{x.get('layer')}:{x.get('scope')}" for x in usable
        ],
        "regions_incomplete": list(incomplete),
        "sources": list((layer_summary or {}).get("sources") or []),
        "licences": list((layer_summary or {}).get("licences") or []),
        "directional_routing_coverage": gap,
        "attribute_conflicts": {
            "has_conflicts": bool(conflicts.get("has_conflicts")),
            "conflict_field_count": int(conflicts.get("conflict_field_count") or 0),
            "entity_id": conflicts.get("entity_id"),
            "worst_severity": conflicts.get("worst_severity"),
            "cross_licence_domain": bool(
                conflicts.get("cross_licence_domain")),
        } if conflicts else None,
        "freshness": {
            "stale_count": len(fresh.get("stale") or []),
            "unknown_age_count": len(fresh.get("unknown_age") or []),
            "fresh_count": len(fresh.get("fresh") or []),
        } if fresh else None,
        "soft_mode_gaps": {
            "missing_fields": missing_soft,
            "evaluation_only_blocked": list(
                soft.get("evaluation_only_blocked") or []),
        } if soft else None,
        "soft_mode_rights": {
            "source_id": rights.get("source_id"),
            "may_admit": bool(rights.get("may_admit")),
            "hard_blocked": bool(rights.get("hard_blocked")),
            "completed_steps": int(rights.get("completed_steps") or 0),
        } if rights else None,
        "spatial_subscriptions": {
            "subscription_count": int(subs.get("subscription_count") or 0),
            "overlap_count": int(subs.get("overlap_count") or 0),
        } if subs else None,
        "source_overlaps": {
            "overlap_count": int(overlaps.get("overlap_count") or 0),
            "cross_licence_overlap_count": int(
                overlaps.get("cross_licence_overlap_count") or 0),
        } if overlaps else None,
        "feature_gaps": {
            "missing_features": list(gaps.get("missing_features") or []),
            "complete": gaps.get("complete"),
        } if gaps else None,
        "package_structure": struct if struct.get("known") else None,
        "questions": {
            "which_regions_usable": [f"{x.get('layer')}:{x.get('scope')}"
                                     for x in usable],
            "which_regions_incomplete": list(incomplete),
            "which_sources": list((layer_summary or {}).get("sources") or []),
            "which_licences": list((layer_summary or {}).get("licences") or []),
            "poor_directional_routing": not gap.get("directional_routing_ready"),
            "has_attribute_conflicts": bool(conflicts.get("has_conflicts")),
            "high_severity_conflicts": (
                conflicts.get("worst_severity") == "high"
            ),
            "has_stale_layers": bool(fresh.get("stale")),
            "missing_soft_mode_fields": missing_soft,
            "has_overlapping_subscriptions": bool(
                int(subs.get("overlap_count") or 0) > 0),
            "has_multi_source_overlaps": bool(
                int(overlaps.get("overlap_count") or 0) > 0),
            "has_cross_licence_overlaps": bool(
                int(overlaps.get("cross_licence_overlap_count") or 0) > 0),
            "missing_expected_features": list(
                gaps.get("missing_features") or []),
            "package_structure_issues": bool(
                struct.get("known") and not struct.get("structure_ok")),
        },
    }


def freshness_report(
        rows: list[Mapping[str, Any]],
        *,
        as_of: str | None = None,
        stale_after_days: int = 365,
) -> dict:
    """Classify layers by ``updated_at`` age without inventing timestamps.

    Rows missing ``updated_at`` are ``unknown_age`` — not assumed fresh.
    ``as_of`` is an ISO date/datetime string; defaults to UTC now.
    """
    from datetime import datetime

    if as_of:
        now = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    else:
        now = datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    fresh, stale, unknown = [], [], []
    for r in rows:
        if not isinstance(r, Mapping):
            continue
        layer = str(r.get("layer") or r.get("layer_id") or "unknown")
        scope = str(r.get("scope") or "default")
        key = f"{layer}:{scope}"
        upd = r.get("updated_at")
        if not upd:
            unknown.append(key)
            continue
        try:
            ts = datetime.fromisoformat(str(upd).replace("Z", "+00:00"))
        except ValueError:
            unknown.append(key)
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        age_days = (now - ts).total_seconds() / 86400.0
        slot = {"key": key, "updated_at": str(upd), "age_days": round(age_days, 2)}
        if age_days > stale_after_days:
            stale.append(slot)
        else:
            fresh.append(slot)
    return {
        "as_of": now.isoformat(),
        "stale_after_days": stale_after_days,
        "fresh": fresh,
        "stale": stale,
        "unknown_age": sorted(set(unknown)),
        "note": (
            "Missing updated_at is unknown_age — not treated as fresh or stale"
        ),
    }


def source_overlap_report(rows: list[Mapping[str, Any]]) -> dict:
    """List layer:scope keys supplied by more than one source dataset.

    Does not invent multi-source joins — only reports when inventory rows
    already name distinct ``source_dataset_id`` values for the same key.
    Cross-licence overlaps are flagged when ``licence_domain`` differs.
    """
    by_key: dict[str, dict] = {}
    for r in rows:
        if not isinstance(r, Mapping):
            continue
        layer = str(r.get("layer") or r.get("layer_id") or "unknown")
        scope = str(r.get("scope") or "default")
        key = f"{layer}:{scope}"
        slot = by_key.setdefault(key, {
            "sources": set(), "licences": set(),
        })
        src = r.get("source_dataset_id")
        if isinstance(src, str) and src:
            slot["sources"].add(src)
        lic = r.get("licence_domain")
        if isinstance(lic, str) and lic:
            slot["licences"].add(lic)
    overlaps = []
    cross_licence = []
    for key, slot in sorted(by_key.items()):
        sources = sorted(slot["sources"])
        licences = sorted(slot["licences"])
        if len(sources) > 1:
            entry = {
                "key": key,
                "sources": sources,
                "licences": licences,
            }
            overlaps.append(entry)
            if len(licences) > 1:
                cross_licence.append(entry)
    return {
        "overlap_count": len(overlaps),
        "cross_licence_overlap_count": len(cross_licence),
        "overlaps": overlaps,
        "cross_licence_overlaps": cross_licence,
        "note": (
            "Overlap means multiple named sources for one layer:scope; "
            "does not merge attributes across licence domains."
        ),
    }


def expected_feature_gaps(
        layer_summary: Mapping[str, Any] | None,
        expected_features: list[str] | tuple[str, ...] | None,
) -> dict:
    """Compare expected feature/layer names against usable inventory.

    ``expected_features`` are bare layer names (e.g. ``roads``, ``places``).
    A feature is present if any usable ``layer:scope`` row matches the name.
    Missing expected features are reported — never fabricated as present.
    """
    expected = [str(x) for x in (expected_features or []) if str(x)]
    layers = (layer_summary or {}).get("layers") or []
    present = sorted({
        str(x.get("layer"))
        for x in layers
        if isinstance(x, Mapping) and x.get("usable") and x.get("layer")
    })
    present_set = set(present)
    missing = [f for f in expected if f not in present_set]
    unexpected = sorted(present_set - set(expected)) if expected else []
    return {
        "expected": list(expected),
        "present_layers": present,
        "missing_features": missing,
        "unexpected_present": unexpected,
        "complete": len(missing) == 0 if expected else None,
        "note": (
            "Completeness is relative to the caller-supplied expected list; "
            "does not invent global geographic coverage."
        ),
    }


def package_structure_gap(structure: Mapping[str, Any] | None) -> dict:
    """Interpret ``package.verify_structure`` for coverage Q&A.

    Does not invent geometry fixes. Reports edge/turn/directionality
    flags from an already-run structure report.
    """
    if not isinstance(structure, Mapping):
        return {
            "known": False,
            "structure_ok": False,
            "reason": "no package structure report",
        }
    raw_edge = structure.get("edge_qc")
    edge = raw_edge if isinstance(raw_edge, Mapping) else {}
    raw_turn = structure.get("turn_qc")
    turn = raw_turn if isinstance(raw_turn, Mapping) else {}
    raw_dir = structure.get("directionality")
    directionality = raw_dir if isinstance(raw_dir, Mapping) else {}
    ok = bool(structure.get("ok"))
    return {
        "known": True,
        "structure_ok": ok,
        "edge_issue_count": int(edge.get("issue_count") or 0),
        "turn_issue_count": int(turn.get("issue_count") or 0),
        "directionality_completeness": directionality.get(
            "directionality_completeness"),
        "exploratory_both_ways_edges": directionality.get(
            "exploratory_both_ways_edges"),
        "generation_id": structure.get("generation_id"),
        "reason": None if ok else "package structure QC reported issues",
    }


def routing_directionality_gap(summary: Mapping[str, Any] | None) -> dict:
    """Interpret a directionality completeness summary for coverage Q&A.

    Also accepts ``meridian.routing.uncertainty.summarize_uncertainty``
    output (``counts`` / ``verified_oneway_ready``).
    """
    if not isinstance(summary, Mapping):
        return {
            "known": False,
            "directional_routing_ready": False,
            "reason": "no directionality summary",
        }
    # Uncertainty module shape
    counts = summary.get("counts")
    if isinstance(counts, Mapping):
        total = int(summary.get("edge_count") or sum(int(v or 0) for v in counts.values()))
        unknown = int(counts.get("unknown") or 0)
        low = int(counts.get("low_confidence") or 0)
        stale = int(counts.get("stale") or 0)
        disputed = int(counts.get("disputed") or 0)
        asserted = int(counts.get("asserted") or 0)
        ready = bool(summary.get("verified_oneway_ready")) and total > 0
        return {
            "known": total > 0,
            "edge_count": total,
            "unknown": unknown,
            "low_confidence": low,
            "stale": stale,
            "disputed": disputed,
            "asserted": asserted,
            "directional_routing_ready": ready,
            "reason": (
                None if ready else
                "uncertainty states present; exploratory both-ways is not verified"
            ),
        }
    unknown = int(summary.get("unknown") or summary.get("count_unknown") or 0)
    total = int(summary.get("total") or summary.get("edge_count") or 0)
    asserted_no = int(summary.get("no") or summary.get("count_no") or 0)
    asserted_ow = (
        int(summary.get("yes") or 0)
        + int(summary.get("reverse") or 0)
    )
    ready = total > 0 and unknown == 0 and (asserted_ow > 0 or asserted_no == total)
    return {
        "known": total > 0,
        "edge_count": total,
        "unknown": unknown,
        "asserted_oneway": asserted_ow,
        "asserted_bidirectional": asserted_no,
        "directional_routing_ready": ready,
        "reason": (
            None if ready else
            "unknown directionality remains; exploratory both-ways is not verified"
        ),
    }
