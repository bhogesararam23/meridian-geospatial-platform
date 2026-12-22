"""Compose vegetation index gates with temporal asset pair planning.

Does not invent reflectance calibration or acquisition times.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .temporal_catalogue import inventory_temporal_assets, plan_temporal_pairs
from .vegetation_catalogue import (
    gate_index_enablement,
    inventory_vegetation_indices,
)


def compose_vegetation_temporal(
        *,
        assets: Sequence[Mapping],
        index_ids: Sequence[str] | None = None,
        evidence_refs: Sequence[str] | None = None,
        max_pairs: int = 64,
        include_research_indices: bool = True,
) -> dict:
    """Fold vegetation inventory/gates with temporal change pairs."""
    veg = inventory_vegetation_indices(include_research=include_research_indices)
    wanted = [str(i).strip().lower() for i in (index_ids or ("ndvi",)) if str(i).strip()]
    gates = [
        gate_index_enablement(iid, evidence_refs=evidence_refs)
        for iid in wanted
    ]
    temporal = inventory_temporal_assets(assets)
    pairs = plan_temporal_pairs(temporal, max_pairs=max_pairs)
    return {
        "ok": True,
        "vegetation": veg,
        "index_gates": gates,
        "temporal": temporal,
        "pairs": pairs,
        "calibration_invented": False,
        "times_invented": False,
        "production_ready": False,
        "executed": False,
        "note": (
            "Vegetation + temporal compose only — does not invent "
            "reflectance scale/offset or acquisition times; prefer GDAL."
        ),
    }
