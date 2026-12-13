"""Streaming extract planning over ZIP central-directory listings.

Filters members without extracting. Prefer Go ``list_zip_members`` (≥0.1.19)
for the listing; this module is pure planning over that JSON.
Does not bypass dataset authorization policy.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


def plan_from_members(
        members: Sequence[Mapping[str, Any]] | None,
        *,
        include_suffixes: Sequence[str] | None = None,
        exclude_suffixes: Sequence[str] | None = None,
        max_uncompressed_bytes: int | None = None,
        skip_dirs: bool = True,
) -> dict:
    """Select ZIP members for sequential extraction.

    ``include_suffixes`` / ``exclude_suffixes`` are case-insensitive
    (e.g. ``.shp``, ``.dbf``). Never extracts; returns a plan only.
    """
    include = tuple(s.lower() for s in (include_suffixes or ()))
    exclude = tuple(s.lower() for s in (exclude_suffixes or ()))
    selected = []
    skipped = []
    total_uncompressed = 0
    for m in members or []:
        if not isinstance(m, Mapping):
            continue
        name = str(m.get("name") or "")
        is_dir = bool(m.get("is_dir"))
        try:
            unc = int(m.get("uncompressed_size") or 0)
        except (TypeError, ValueError):
            unc = 0
        try:
            comp = int(m.get("compressed_size") or 0)
        except (TypeError, ValueError):
            comp = 0
        reason = None
        if skip_dirs and (is_dir or name.endswith("/")):
            reason = "directory"
        elif include and not any(name.lower().endswith(sfx) for sfx in include):
            reason = "include_suffix_miss"
        elif exclude and any(name.lower().endswith(sfx) for sfx in exclude):
            reason = "exclude_suffix"
        elif (
            max_uncompressed_bytes is not None
            and unc > int(max_uncompressed_bytes)
        ):
            reason = "uncompressed_too_large"
        row = {
            "name": name,
            "compressed_size": comp,
            "uncompressed_size": unc,
            "method": m.get("method"),
            "is_dir": is_dir,
        }
        if reason:
            skipped.append({**row, "reason": reason})
        else:
            selected.append(row)
            total_uncompressed += unc
    return {
        "ok": True,
        "selected_count": len(selected),
        "skipped_count": len(skipped),
        "selected": selected,
        "skipped": skipped,
        "selected_uncompressed_bytes": total_uncompressed,
        "note": (
            "Plan only — extraction must remain policy-authorized and "
            "prefer streaming member reads; Go list_zip_members supplies listings."
        ),
    }
