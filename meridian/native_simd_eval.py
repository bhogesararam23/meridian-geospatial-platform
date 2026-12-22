"""SIMD / C++ adoption evaluation gates for meridian-geo (research).

Records when SIMD or C++ would be justified. Does not enable SIMD or
scaffold C++ without measured benefit.
"""
from __future__ import annotations

from collections.abc import Sequence


def evaluate_simd_case(
        *,
        kernel_id: str,
        scalar_ns_per_op: float | None = None,
        simd_ns_per_op: float | None = None,
        evidence_refs: Sequence[str] | None = None,
        min_speedup: float = 1.5,
) -> dict:
    """Gate SIMD adoption for one kernel."""
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    speedup = None
    if (scalar_ns_per_op is not None and simd_ns_per_op is not None
            and simd_ns_per_op > 0 and scalar_ns_per_op > 0):
        speedup = float(scalar_ns_per_op) / float(simd_ns_per_op)
    allowed = bool(speedup is not None and speedup >= min_speedup and refs)
    return {
        "ok": True,
        "kernel_id": str(kernel_id),
        "speedup": None if speedup is None else round(speedup, 4),
        "min_speedup": float(min_speedup),
        "evidence_refs": refs,
        "simd_adopted": False,
        "allowed": allowed,
        "note": (
            "SIMD eval only — simd_adopted stays false until owner enables "
            "a measured kernel path; no auto-vectorization claims."
        ),
    }


def evaluate_cxx_case(
        *,
        component_id: str,
        rust_ns_per_op: float | None = None,
        cxx_ns_per_op: float | None = None,
        evidence_refs: Sequence[str] | None = None,
        min_speedup: float = 2.0,
        ffi_overhead_ns: float | None = None,
) -> dict:
    """Gate C++ scaffold for a component vs Rust."""
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    speedup = None
    if (rust_ns_per_op is not None and cxx_ns_per_op is not None
            and cxx_ns_per_op > 0 and rust_ns_per_op > 0):
        speedup = float(rust_ns_per_op) / float(cxx_ns_per_op)
    # FFI overhead can erase gains.
    net = speedup
    if speedup is not None and ffi_overhead_ns is not None and cxx_ns_per_op:
        # Approximate: effective cxx time includes FFI per op.
        effective = float(cxx_ns_per_op) + float(ffi_overhead_ns)
        net = float(rust_ns_per_op) / effective if effective > 0 else None
    allowed = bool(net is not None and net >= min_speedup and refs)
    return {
        "ok": True,
        "component_id": str(component_id),
        "speedup": None if speedup is None else round(speedup, 4),
        "net_speedup_after_ffi": None if net is None else round(net, 4),
        "min_speedup": float(min_speedup),
        "evidence_refs": refs,
        "cxx_scaffold": False,
        "allowed": allowed,
        "note": (
            "C++ eval only — cxx_scaffold stays false; prefer Rust unless "
            "measured net speedup clears the gate after FFI overhead."
        ),
    }


def inventory_native_accel() -> dict:
    return {
        "ok": True,
        "simd_adopted": False,
        "cxx_scaffold": False,
        "note": (
            "No SIMD/C++ scaffold in Campaign 03 — evaluate via "
            "evaluate_simd_case / evaluate_cxx_case with measured refs."
        ),
    }
