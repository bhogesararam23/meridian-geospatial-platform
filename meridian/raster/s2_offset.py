"""Sentinel-2 L2A BOA offset resolution from STAC item metadata (#195 / I2-3).

``raster:bands[].offset`` is unreliable for ``sentinel-2-l2a`` items: the
provider harmonised *some* COGs so the +1000 DN offset is already applied in
the pixels while the declared ``offset`` still says ``-0.1`` (Element84
earth-search issue #71, still open; see also issue #9 and #66).

The authoritative per-item signal is the item property
``earthsearch:boa_offset_applied`` (Element84
``docs/collections/sentinel-2-l2a.md``):

- ``True``  → the offset is already in the pixel values → effective offset 0.
- ``False`` → not applied → apply the declared ``raster:bands`` offset.
- absent    → fall back to ``s2:processing_baseline`` (the +1000 DN bias only
  exists for baseline >= 04.00); if that is also absent the offset stays
  *unverified* and the caller must say so.

Caveat (earth-search issue #66): even the flag has been observed wrong, so
the result is recorded as evidence, not proof — the pixel-statistics guard in
``indices.compute_index_cog`` remains the last line of defence.
"""
from __future__ import annotations

_OFFSET_TOL = 1e-12


def resolve_s2_offset(props: dict, declared_offset: float,
                      assume_offset: float | None = None) -> dict:
    """Resolve the effective band offset for a Sentinel-2 L2A STAC item.

    ``props`` is ``item["properties"]``; ``declared_offset`` is the value from
    ``assets.<band>.raster:bands[0].offset``; ``assume_offset`` is the
    analyst's explicit override (``--assume-offset``).

    Returns a dict::

        {"used": float,               # offset to apply: reflectance = dn*scale + used
         "expected": float | None,    # offset the item metadata supports
         "evidence": str,             # which signal decided `expected`
         "contradiction": bool}       # assume_offset contradicts `expected`

    Raises ValueError when ``assume_offset`` contradicts the authoritative
    ``earthsearch:boa_offset_applied`` flag — the caller must resolve the
    disagreement explicitly rather than have the flag silently overridden.
    """
    flag = props.get("earthsearch:boa_offset_applied")
    expected: float | None
    if flag is True:
        expected, evidence = 0.0, "earthsearch:boa_offset_applied=true"
    elif flag is False:
        expected, evidence = float(declared_offset), \
            "earthsearch:boa_offset_applied=false"
    else:
        baseline = props.get("s2:processing_baseline")
        b: float | None = None
        if baseline is not None:
            try:
                b = float(baseline)
            except (TypeError, ValueError):
                b = None
        if b is not None:
            # baseline >= 04.00 introduced the +1000 DN bias → the declared
            # (negative) offset applies; earlier baselines never had it.
            expected = (float(declared_offset) if b >= 4.0 else 0.0)
            evidence = f"s2:processing_baseline={baseline}"
        else:
            expected, evidence = None, "unverified"

    contradiction = (assume_offset is not None and expected is not None
                     and abs(float(assume_offset) - expected) > _OFFSET_TOL)
    if contradiction:
        raise ValueError(
            f"--assume-offset {assume_offset} contradicts the item's offset "
            f"evidence ({evidence} → expected {expected}); refusing to "
            "override the authoritative signal without resolving it first "
            "(earth-search issue #71: raster:bands.offset is unreliable; "
            "earthsearch:boa_offset_applied is authoritative)")

    used = (float(assume_offset) if assume_offset is not None
            else expected if expected is not None else float(declared_offset))
    return {"used": used, "expected": expected, "evidence": evidence,
            "contradiction": contradiction}
