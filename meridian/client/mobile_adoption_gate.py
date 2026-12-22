"""Mobile / native client adoption gate without scaffolding.

Requires measured benefit + product demand before any mobile renderer
is adopted. Does not create native projects.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .desktop_adoption_gate import gate_desktop_adoption


def gate_mobile_adoption(
        *,
        measured_benefit: Mapping | None = None,
        evidence_refs: Sequence[str] | None = None,
        product_demand: bool = False,
) -> dict:
    """Gate native_mobile adoption; WebGL2 retained."""
    gate = gate_desktop_adoption(
        candidate_id="native_mobile",
        measured_benefit=measured_benefit,
        evidence_refs=evidence_refs,
        product_demand=product_demand,
    )
    return {
        **gate,
        "rewrite_webgl2": False,
        "note": (
            "Mobile adoption gate — never scaffolds native apps; "
            "WebGL2 retained; adopt stays false until owner review with "
            "measured evidence."
        ),
    }
