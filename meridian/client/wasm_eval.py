"""Rust WASM / WebAssembly adoption evaluation (research gates).

Refuses scaffolding WebAssembly client paths without measured benefit
versus the existing WebGL2 + Worker decode stack.
"""
from __future__ import annotations

from typing import Mapping, Sequence


CANDIDATES = (
    {
        "id": "rust_wasm_decode",
        "baseline": "js_mvt_decode",
        "requires_evidence": True,
        "note": "Decode offload via WASM — only if Worker path insufficient",
    },
    {
        "id": "rust_wasm_snap",
        "baseline": "planar_js_snap",
        "requires_evidence": True,
        "note": "Client-side snap — prefer server map-match unless offline",
    },
)


def inventory_wasm_candidates() -> dict:
    return {
        "ok": True,
        "candidates": [dict(c) for c in CANDIDATES],
        "webgl2_retained": True,
        "scaffold": False,
        "note": (
            "WASM inventory only — does not scaffold crates or rewrite "
            "the WebGL2 renderer."
        ),
    }


def gate_wasm_adoption(
        candidate_id: str,
        *,
        measured_speedup: float | None = None,
        min_speedup: float = 1.3,
        evidence_refs: Sequence[str] | None = None,
        jank_improved: bool = False,
) -> dict:
    """Refuse WASM adoption without speedup + jank evidence + refs."""
    match = next((c for c in CANDIDATES if c["id"] == candidate_id), None)
    if match is None:
        return {
            "ok": False,
            "candidate_id": candidate_id,
            "allowed": False,
            "reason": "unknown_candidate",
            "scaffold": False,
        }
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    speedup_ok = (
        measured_speedup is not None
        and float(measured_speedup) >= float(min_speedup)
    )
    allowed = speedup_ok and bool(refs) and bool(jank_improved)
    return {
        "ok": True,
        "candidate_id": candidate_id,
        "allowed": allowed,
        "scaffold": False,
        "webgl2_retained": True,
        "measured_speedup": measured_speedup,
        "min_speedup": float(min_speedup),
        "jank_improved": bool(jank_improved),
        "evidence_refs": refs,
        "reason": (
            None if allowed else
            "need measured_speedup>=min, jank_improved, evidence_refs"
        ),
        "note": (
            "Even when allowed, scaffold stays false — owner must approve "
            "a separate client ADR before any WASM crate lands."
        ),
    }
