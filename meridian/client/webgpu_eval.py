"""WebGPU adoption evaluation gate (research).

Requires measured benefit vs WebGL2 before any rewrite. Does not
scaffold WebGPU renderers.
"""
from __future__ import annotations

from collections.abc import Sequence

from .platform_strategy import gate_adoption


def evaluate_webgpu(
        *,
        measured_benefit: bool = False,
        evidence_refs: Sequence[str] | None = None,
        fps_delta: float | None = None,
        jank_delta_ms: float | None = None,
) -> dict:
    """Evaluate whether WebGPU may proceed past research."""
    gate = gate_adoption(
        "webgpu",
        measured_benefit=bool(measured_benefit),
        evidence_refs=evidence_refs,
    )
    benefit = {
        "fps_delta": fps_delta,
        "jank_delta_ms": jank_delta_ms,
    }
    return {
        "ok": True,
        "gate": gate,
        "measured_benefit_detail": benefit,
        "adopt": False,
        "scaffolded": False,
        "rewrite_webgl2": False,
        "benefit_invented": False,
        "note": (
            "WebGPU eval only — never rewrites WebGL2 or scaffolds "
            "WebGPU; adopt stays false until owner review with measured "
            "evidence."
        ),
    }
