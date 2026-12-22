"""Cross-platform Meridian client technology inventory (research).

Records measured-criteria gates for WebGL2 / Workers / WASM / WebGPU /
Tauri / Electron / native. Does not scaffold rewrites or claim adoption.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


CANDIDATES = (
    {
        "id": "webgl2_renderer",
        "status": "production_path",
        "layer": "browser",
        "requires_measured_benefit": False,
        "note": "Existing Meridian WebGL2 renderer — retain unless measured gap",
    },
    {
        "id": "web_workers",
        "status": "optional_parallelism",
        "layer": "browser",
        "requires_measured_benefit": True,
        "note": "Decode/prefetch off main thread — justify with decode_bench",
    },
    {
        "id": "offscreencanvas",
        "status": "research",
        "layer": "browser",
        "requires_measured_benefit": True,
        "note": "Pair with Workers; no rewrite without FPS/jank evidence",
    },
    {
        "id": "rust_wasm",
        "status": "research",
        "layer": "browser",
        "requires_measured_benefit": True,
        "note": "Only if JS decode/path kernels show measurable deficit",
    },
    {
        "id": "webgpu",
        "status": "research",
        "layer": "browser",
        "requires_measured_benefit": True,
        "note": "Do not replace WebGL2 without demonstrated benefit",
    },
    {
        "id": "artifact_cache",
        "status": "planning",
        "layer": "offline",
        "requires_measured_benefit": False,
        "note": "client.artifact_cache_plan — residency under byte budget",
    },
    {
        "id": "tauri",
        "status": "deferred",
        "layer": "desktop",
        "requires_measured_benefit": True,
        "note": "Not scaffolded — needs offline/nav product demand",
    },
    {
        "id": "electron",
        "status": "deferred",
        "layer": "desktop",
        "requires_measured_benefit": True,
        "note": "Heavier than Tauri; prefer evidence-led choice",
    },
    {
        "id": "native_mobile",
        "status": "deferred",
        "layer": "mobile",
        "requires_measured_benefit": True,
        "note": "No mobile renderer scaffold without product scope",
    },
)


def inventory_client_platforms(
        *,
        include_deferred: bool = True,
) -> dict:
    """Return the client technology inventory snapshot."""
    rows = []
    for c in CANDIDATES:
        if not include_deferred and c["status"] == "deferred":
            continue
        rows.append(dict(c))
    return {
        "ok": True,
        "candidate_count": len(rows),
        "candidates": rows,
        "rewrite_webgl2": False,
        "note": (
            "Inventory only — does not scaffold clients or rewrite the "
            "existing WebGL2 renderer."
        ),
    }


def gate_adoption(
        candidate_id: str,
        *,
        measured_benefit: bool,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Decide whether a candidate may proceed past research.

    ``measured_benefit`` must be True when the candidate requires it.
    Evidence refs are caller-supplied paths/SHAs — never invented.
    """
    match = next((c for c in CANDIDATES if c["id"] == candidate_id), None)
    if match is None:
        return {
            "ok": False,
            "candidate_id": candidate_id,
            "allowed": False,
            "reason": "unknown_candidate",
        }
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    needs = bool(match["requires_measured_benefit"])
    allowed = (not needs) or (measured_benefit and bool(refs))
    return {
        "ok": True,
        "candidate_id": candidate_id,
        "status": match["status"],
        "requires_measured_benefit": needs,
        "measured_benefit": bool(measured_benefit),
        "evidence_refs": refs,
        "allowed": allowed,
        "reason": (
            None if allowed else
            ("measured_benefit and evidence_refs required"
             if needs else "blocked")
        ),
        "note": (
            "Adoption gate only — does not enable features or rewrite "
            "renderers."
        ),
    }


def summarize_strategy(
        inventory: Mapping | None = None,
        *,
        include_wasm_eval: bool = True,
) -> dict:
    inv = inventory or inventory_client_platforms()
    by_status: dict[str, int] = {}
    for c in inv.get("candidates") or []:
        st = str(c.get("status") or "unknown")
        by_status[st] = by_status.get(st, 0) + 1
    wasm = None
    if include_wasm_eval:
        from .wasm_eval import inventory_wasm_candidates
        wasm = inventory_wasm_candidates()
    return {
        "ok": True,
        "candidate_count": inv.get("candidate_count"),
        "by_status": by_status,
        "rewrite_webgl2": False,
        "wasm_eval": wasm,
        "note": inv.get("note"),
    }
