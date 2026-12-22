"""Compose WASM adoption gates with offline cache plans (research).

Does not scaffold crates or rewrite WebGL2 without measured benefit.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .offline_cache_compose import compose_offline_cache
from .wasm_eval import gate_wasm_adoption, inventory_wasm_candidates


def compose_wasm_offline(
        *,
        candidate_id: str,
        release_id: str,
        tileset_id: str,
        artifacts: Sequence[Mapping],
        max_bytes: int,
        measured_speedup: float | None = None,
        evidence_refs: Sequence[str] | None = None,
        jank_improved: bool = False,
        sample_digests: Sequence[str] | None = None,
) -> dict:
    """Fold WASM adoption gate with offline cache composition."""
    inv = inventory_wasm_candidates()
    gate = gate_wasm_adoption(
        candidate_id,
        measured_speedup=measured_speedup,
        evidence_refs=evidence_refs,
        jank_improved=jank_improved,
    )
    offline = compose_offline_cache(
        release_id=release_id,
        tileset_id=tileset_id,
        artifacts=artifacts,
        max_bytes=max_bytes,
        sample_digests=sample_digests,
    )
    return {
        "ok": True,
        "inventory": inv,
        "wasm_gate": gate,
        "offline_cache": offline,
        "scaffold": False,
        "rewrite_webgl2": False,
        "activated": False,
        "note": (
            "WASM + offline compose only — does not scaffold crates or "
            "rewrite WebGL2; adoption stays evidence-gated."
        ),
    }
