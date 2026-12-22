"""Web Worker / OffscreenCanvas decode offload planning (research).

Pairs decode-bench evidence with platform_strategy gates. Does not
rewrite the WebGL2 renderer or spawn workers.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .platform_strategy import gate_adoption


def plan_decode_offload(
        *,
        main_thread_decode_ms_p50: float | None = None,
        worker_decode_ms_p50: float | None = None,
        evidence_refs: Sequence[str] | None = None,
        prefer_offscreencanvas: bool = False,
) -> dict:
    """Recommend whether to pursue Worker decode offload.

    Timing fields are caller-measured — never invented. Without both
    timings, recommendation stays ``retain_main_thread``.
    """
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    measured = (
        main_thread_decode_ms_p50 is not None
        and worker_decode_ms_p50 is not None
        and main_thread_decode_ms_p50 > 0
        and worker_decode_ms_p50 > 0
    )
    speedup = None
    if measured:
        speedup = float(main_thread_decode_ms_p50) / float(worker_decode_ms_p50)

    workers_gate = gate_adoption(
        "web_workers",
        measured_benefit=bool(measured and speedup and speedup >= 1.15),
        evidence_refs=refs,
    )
    canvas_gate = gate_adoption(
        "offscreencanvas",
        measured_benefit=bool(
            prefer_offscreencanvas and workers_gate.get("allowed")),
        evidence_refs=refs,
    )

    if workers_gate.get("allowed"):
        recommendation = "prototype_worker_decode"
    else:
        recommendation = "retain_main_thread"

    return {
        "ok": True,
        "recommendation": recommendation,
        "main_thread_decode_ms_p50": main_thread_decode_ms_p50,
        "worker_decode_ms_p50": worker_decode_ms_p50,
        "speedup": None if speedup is None else round(speedup, 4),
        "web_workers_gate": workers_gate,
        "offscreencanvas_gate": canvas_gate,
        "rewrite_webgl2": False,
        "note": (
            "Decode offload plan only — does not spawn Workers or rewrite "
            "WebGL2; require ≥1.15× p50 speedup plus evidence refs."
        ),
    }


def summarize_offload(plan: Mapping) -> dict:
    return {
        "ok": bool(plan.get("ok")),
        "recommendation": plan.get("recommendation"),
        "speedup": plan.get("speedup"),
        "rewrite_webgl2": False,
        "note": plan.get("note"),
    }
