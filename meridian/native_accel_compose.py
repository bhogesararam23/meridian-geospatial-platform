"""Compose SIMD and C++ adoption evals into one native accel card.

Never sets simd_adopted or cxx_scaffold true from this composition alone.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .native_simd_eval import (
    evaluate_cxx_case,
    evaluate_simd_case,
    inventory_native_accel,
)


def compose_native_accel(
        *,
        simd_cases: Sequence[Mapping] | None = None,
        cxx_cases: Sequence[Mapping] | None = None,
) -> dict:
    """Fold caller-supplied SIMD/C++ measurement cases into one report."""
    inv = inventory_native_accel()
    simd_rows = []
    for raw in simd_cases or []:
        if not isinstance(raw, Mapping):
            continue
        simd_rows.append(evaluate_simd_case(
            kernel_id=str(raw.get("kernel_id") or ""),
            scalar_ns_per_op=raw.get("scalar_ns_per_op"),
            simd_ns_per_op=raw.get("simd_ns_per_op"),
            evidence_refs=raw.get("evidence_refs"),
            min_speedup=float(raw.get("min_speedup") or 1.5),
        ))
    cxx_rows = []
    for raw in cxx_cases or []:
        if not isinstance(raw, Mapping):
            continue
        cxx_rows.append(evaluate_cxx_case(
            component_id=str(raw.get("component_id") or ""),
            rust_ns_per_op=raw.get("rust_ns_per_op"),
            cxx_ns_per_op=raw.get("cxx_ns_per_op"),
            evidence_refs=raw.get("evidence_refs"),
            min_speedup=float(raw.get("min_speedup") or 2.0),
            ffi_overhead_ns=raw.get("ffi_overhead_ns"),
        ))
    any_simd_allowed = any(r.get("allowed") for r in simd_rows)
    any_cxx_allowed = any(r.get("allowed") for r in cxx_rows)
    return {
        "ok": True,
        "inventory": inv,
        "simd_cases": simd_rows,
        "cxx_cases": cxx_rows,
        "any_simd_allowed": any_simd_allowed,
        "any_cxx_allowed": any_cxx_allowed,
        "simd_adopted": False,
        "cxx_scaffold": False,
        "note": (
            "Native accel compose only — simd_adopted and cxx_scaffold "
            "stay false; prefer Rust until measured net speedup clears gates."
        ),
    }
