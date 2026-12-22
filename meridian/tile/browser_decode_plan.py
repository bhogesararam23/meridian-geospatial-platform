"""Browser decode performance verification planning (research).

Links tile verify_chain decode_fingerprint step to client decode_offload
gates. Does not run the renderer or claim FPS.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.client.decode_offload_plan import plan_decode_offload
from .verify_chain import plan_verify_chain


def plan_browser_decode_verify(
        *,
        release_id: str,
        tileset_id: str,
        sample_digests: Sequence[str] | None = None,
        sample_xyz: Sequence[str] | None = None,
        main_thread_decode_ms_p50: float | None = None,
        worker_decode_ms_p50: float | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Compose release→browser chain with decode offload recommendation."""
    chain = plan_verify_chain(
        release_id=release_id,
        tileset_id=tileset_id,
        sample_digests=sample_digests,
        sample_xyz=sample_xyz,
    )
    offload = plan_decode_offload(
        main_thread_decode_ms_p50=main_thread_decode_ms_p50,
        worker_decode_ms_p50=worker_decode_ms_p50,
        evidence_refs=evidence_refs,
    )
    return {
        "ok": True,
        "verify_chain": chain,
        "decode_offload": offload,
        "rewrite_webgl2": False,
        "activatable": False,
        "note": (
            "Browser decode verify plan only — does not render tiles or "
            "rewrite WebGL2; activatable stays false."
        ),
    }


def summarize_browser_decode(plan: Mapping) -> dict:
    return {
        "ok": bool(plan.get("ok")),
        "recommendation": (plan.get("decode_offload") or {}).get(
            "recommendation"),
        "activatable": False,
        "rewrite_webgl2": False,
        "note": plan.get("note"),
    }
