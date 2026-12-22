"""Map-match algorithm publish gate (bakeoff → production boundary).

Winner stays null without regional evidence. Never switches the HTTP
map-match path from this gate alone.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def gate_map_match_publish(
        *,
        bakeoff: Mapping | None = None,
        evidence_refs: Sequence[str] | None = None,
        owner_adr_id: str | None = None,
        regional_trace_corpus: bool = False,
) -> dict:
    """Refuse map-match router switch without corpus + ADR + bakeoff winner."""
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    adr = str(owner_adr_id or "").strip() or None
    bo = dict(bakeoff or {})
    winner = bo.get("winner")
    missing = []
    if winner in (None, "", "null"):
        missing.append("bakeoff_winner")
    if not regional_trace_corpus:
        missing.append("regional_trace_corpus")
    if not refs:
        missing.append("evidence_refs")
    if not adr:
        missing.append("owner_adr_id")
    allowed = len(missing) == 0
    return {
        "ok": True,
        "allowed": allowed,
        "production_wired": False,
        "publishable": False,
        "winner": winner,
        "missing": missing,
        "evidence_refs": refs,
        "owner_adr_id": adr,
        "regional_trace_corpus": bool(regional_trace_corpus),
        "note": (
            "Map-match publish gate never sets production_wired — bakeoff "
            "winner stays null without regional evidence + owner ADR."
        ),
    }
