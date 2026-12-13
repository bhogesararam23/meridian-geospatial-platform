"""Coverage intelligence summaries — read-only aggregation helpers.

Answers high-level questions about which layers/scopes have usable
data without inventing geographic completeness. Relies on existing
coverage cell / generation tables; does not replace XYZ cell IDs.
"""
from __future__ import annotations

from typing import Any, Mapping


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
) -> dict:
    """High-level Q&A over coverage + directionality summaries.

    Does not invent geographic completeness beyond provided rows.
    """
    layers = (layer_summary or {}).get("layers") or []
    usable = [x for x in layers if x.get("usable")]
    incomplete = (layer_summary or {}).get("incomplete_layers") or []
    gap = routing_directionality_gap(directionality)
    return {
        "regions_with_usable_data": [
            f"{x.get('layer')}:{x.get('scope')}" for x in usable
        ],
        "regions_incomplete": list(incomplete),
        "sources": list((layer_summary or {}).get("sources") or []),
        "licences": list((layer_summary or {}).get("licences") or []),
        "directional_routing_coverage": gap,
        "questions": {
            "which_regions_usable": [f"{x.get('layer')}:{x.get('scope')}"
                                     for x in usable],
            "which_regions_incomplete": list(incomplete),
            "which_sources": list((layer_summary or {}).get("sources") or []),
            "which_licences": list((layer_summary or {}).get("licences") or []),
            "poor_directional_routing": not gap.get("directional_routing_ready"),
        },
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
