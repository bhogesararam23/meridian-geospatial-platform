"""Human-readable reports for ArchiveStore.gc_unreferenced results.

Does not delete anything. Formats dry-run and delete outcomes for ops.
"""
from __future__ import annotations

from collections.abc import Mapping


def format_gc_report(result: Mapping) -> str:
    """Render a multi-line deletion / dry-run report from ``gc_unreferenced``."""
    lines = []
    dry = bool(result.get("dry_run", True))
    lines.append(f"archive GC {'DRY-RUN' if dry else 'DELETE'}")
    lines.append(f"ok={result.get('ok')} min_age_s={result.get('min_age_s')}")
    lines.append(
        f"candidates={result.get('candidate_count', 0)} "
        f"deleted={result.get('deleted_count', 0)} "
        f"protected_skipped={result.get('protected_skipped_count', 0)} "
        f"too_young={result.get('too_young_count', 0)}"
    )
    if result.get("error"):
        lines.append(f"error={result['error']}")
    for c in result.get("candidates") or []:
        lines.append(
            f"  candidate {c.get('sha256')} "
            f"size={c.get('size_bytes')} age_s={c.get('age_s')}"
        )
    for sha in result.get("protected_skipped") or []:
        lines.append(f"  protected {sha}")
    for sha in result.get("too_young") or []:
        lines.append(f"  too_young {sha}")
    for sha in result.get("deleted") or []:
        lines.append(f"  deleted {sha}")
    for err in result.get("errors") or []:
        lines.append(f"  error {err}")
    lines.append(
        "note=never deletes ledger-referenced or protected digests; "
        "grace period via min_age_s"
    )
    return "\n".join(lines) + "\n"


def summarize_gc(result: Mapping) -> dict:
    """Compact machine-readable summary for logs / CI."""
    candidates = list(result.get("candidates") or [])
    bytes_c = sum(int(c.get("size_bytes") or 0) for c in candidates)
    return {
        "ok": bool(result.get("ok")),
        "dry_run": bool(result.get("dry_run", True)),
        "candidate_count": int(result.get("candidate_count") or 0),
        "deleted_count": int(result.get("deleted_count") or 0),
        "protected_skipped_count": int(
            result.get("protected_skipped_count") or 0),
        "too_young_count": int(result.get("too_young_count") or 0),
        "candidate_bytes": bytes_c,
        "would_delete" if result.get("dry_run", True) else "deleted":
            [c.get("sha256") for c in candidates]
            if result.get("dry_run", True)
            else list(result.get("deleted") or []),
    }
