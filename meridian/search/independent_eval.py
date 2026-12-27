"""Independent (non-circular) search & geocoding evaluation harness (GEO-0015 / #52).

Strictly separates independent ground-truth evaluation from legacy source-derived
regression fixtures. Computes precision, recall, MRR, hit@1, hit@5, hit@10, and
negative false-positive rate, with per-region, per-category, and per-script
breakdowns.

The default dataset path remains the v1 Latin-script fixture so existing callers
and tests keep the same entry point. v2 (non-Latin / multilingual) is opt-in via
``DATASET_V2_PATH``. The Netherlands companion set is opt-in via
``DATASET_NL_PATH`` and does not replace v1 or v2.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from collections.abc import Callable, Iterable

from .normalize import fold_text, script_of

DEFAULT_DATASET_PATH = (
    Path(__file__).resolve().parents[2]
    / "fixtures" / "eval" / "independent_places_v1.json"
)
DATASET_V2_PATH = (
    Path(__file__).resolve().parents[2]
    / "fixtures" / "eval" / "independent_places_v2.json"
)
DATASET_NL_PATH = (
    Path(__file__).resolve().parents[2]
    / "fixtures" / "eval" / "independent_places_nl.json"
)


def _haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def load_independent_dataset(path: str | Path = DEFAULT_DATASET_PATH) -> dict:
    """Load and validate an independent evaluation dataset."""
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("dataset_kind") != "independent":
        raise ValueError(
            f"{p}: dataset_kind={data.get('dataset_kind')!r} is not 'independent'; "
            "refusing to report a source-derived regression fixture as independent evaluation"
        )
    prov = data.get("provenance") or {}
    for req in ("authored_by", "source_independence", "licence"):
        if not prov.get(req):
            raise ValueError(f"{p}: missing provenance.{req}")
    if not isinstance(data.get("cases"), list) or not data["cases"]:
        raise ValueError(f"{p}: cases must be a non-empty list")
    return data


def _empty_breakdown() -> dict:
    return {"cases": 0, "hit_at_1": 0, "matched": 0, "false_positives": 0}


def _case_script(case: dict) -> str:
    explicit = case.get("script")
    if explicit:
        return str(explicit)
    return script_of(case.get("query") or "")


def _result_matches_case(hit: dict, case: dict) -> bool:
    accepted = {fold_text(n) for n in (case.get("accepted_names") or []) if n}
    hit_names = {fold_text(hit.get("name") or "")}
    matched = hit.get("matched_name")
    if isinstance(matched, dict) and matched.get("name"):
        hit_names.add(fold_text(str(matched["name"])))
    elif isinstance(matched, str) and matched:
        hit_names.add(fold_text(matched))
    for alt in hit.get("alt_names") or []:
        if alt:
            hit_names.add(fold_text(str(alt)))
    if accepted and not (accepted & hit_names):
        return False
    exp_cc = case.get("expected_country")
    if exp_cc and (hit.get("country_code") or "").upper() != exp_cc.upper():
        return False
    ref = case.get("ref_point")
    max_km = case.get("max_distance_km")
    if ref is not None and max_km is not None:
        hlon, hlat = hit.get("lon"), hit.get("lat")
        if hlon is None or hlat is None:
            return False
        if _haversine_km(float(ref[0]), float(ref[1]), float(hlon), float(hlat)) > float(max_km):
            return False
    return True


def _normalize_regions(regions: Iterable[str] | None) -> list[str] | None:
    if regions is None:
        return None
    out: list[str] = []
    seen: set[str] = set()
    for raw in regions:
        code = str(raw or "").strip().upper()
        if not code:
            raise ValueError("regions entries must be non-empty ISO country codes")
        if code == "NEGATIVE":
            raise ValueError("regions must not include NEGATIVE; negatives are kept automatically")
        if code not in seen:
            seen.add(code)
            out.append(code)
    if not out:
        raise ValueError("regions must name at least one country code")
    return out


def case_in_region_scope(case: dict, regions: Iterable[str] | None) -> bool:
    """Keep in-scope positives and unavailable probes, plus every negative.

    A country-scoped live index cannot honestly score places that the index
    does not cover. Negatives stay in scope because a regional index must
    still return no hit for fictional names and wrong-country filters.
    """
    wanted = _normalize_regions(regions) if regions is not None else None
    if wanted is None:
        return True
    region = str(case.get("region") or "").upper()
    if region == "NEGATIVE":
        return True
    return region in set(wanted)


def evaluate_search(
    search_fn: Callable[[str, str | None], list[dict]],
    dataset: dict | str | Path = DEFAULT_DATASET_PATH,
    *,
    min_score: float = 0.0,
    regions: Iterable[str] | None = None,
) -> dict:
    """Run an independent evaluation against `search_fn(query, country_filter)`.

    Each returned hit dict should expose ``name`` and optionally ``alt_names``,
    ``country_code``, ``lon``, ``lat``, and ``score``.

    ``regions`` limits positives and unavailable-coverage probes to those
    country codes. Negative cases are always scored. Region-filtered results
    are not a global accuracy claim.
    """
    ds = load_independent_dataset(dataset) if not isinstance(dataset, dict) else dataset
    if ds.get("dataset_kind") != "independent":
        raise ValueError("dataset_kind must be 'independent'")
    wanted = _normalize_regions(regions)
    cases = [c for c in ds["cases"] if case_in_region_scope(c, wanted)]
    if wanted is not None and not any(
            str(c.get("region") or "").upper() in set(wanted) for c in cases):
        raise ValueError(
            f"regions {wanted} matched no positive or coverage cases in {ds.get('dataset_id')}")

    positives = 0
    negatives = 0
    tp_queries = 0
    fp_queries = 0
    hit1 = 0
    hit5 = 0
    hit10 = 0
    rr_sum = 0.0
    neg_fp = 0
    by_region: dict[str, dict] = {}
    by_category: dict[str, dict] = {}
    by_script: dict[str, dict] = {}
    details: list[dict] = []

    for case in cases:
        region = case.get("region") or "UNKNOWN"
        cat = case.get("category") or "unknown"
        script = _case_script(case)
        by_region.setdefault(region, _empty_breakdown())
        by_category.setdefault(cat, _empty_breakdown())
        by_script.setdefault(script, _empty_breakdown())
        by_region[region]["cases"] += 1
        by_category[cat]["cases"] += 1
        by_script[script]["cases"] += 1

        raw_hits = list(search_fn(case["query"], case.get("country_filter")) or [])
        hits = [h for h in raw_hits if float(h.get("score", 1.0)) >= min_score]

        if case.get("expected_positive", True):
            positives += 1
            rank = None
            for i, h in enumerate(hits[:10], start=1):
                if _result_matches_case(h, case):
                    rank = i
                    break
            if rank is not None:
                tp_queries += 1
                rr_sum += 1.0 / rank
                if rank == 1:
                    hit1 += 1
                    by_region[region]["hit_at_1"] += 1
                    by_category[cat]["hit_at_1"] += 1
                    by_script[script]["hit_at_1"] += 1
                if rank <= 5:
                    hit5 += 1
                if rank <= 10:
                    hit10 += 1
                by_region[region]["matched"] += 1
                by_category[cat]["matched"] += 1
                by_script[script]["matched"] += 1
            elif hits:
                fp_queries += 1
                by_region[region]["false_positives"] += 1
                by_category[cat]["false_positives"] += 1
                by_script[script]["false_positives"] += 1
            details.append({"id": case["id"], "expected_positive": True, "rank": rank, "returned": len(hits)})
        else:
            negatives += 1
            if hits:
                neg_fp += 1
                fp_queries += 1
                by_region[region]["false_positives"] += 1
                by_category[cat]["false_positives"] += 1
                by_script[script]["false_positives"] += 1
            details.append({"id": case["id"], "expected_positive": False, "false_positive": bool(hits), "returned": len(hits)})

    recall = round(tp_queries / positives, 4) if positives else 0.0
    precision = round(tp_queries / (tp_queries + fp_queries), 4) if (tp_queries + fp_queries) else 0.0
    mrr = round(rr_sum / positives, 4) if positives else 0.0
    return {
        "dataset_id": ds.get("dataset_id"),
        "dataset_kind": "independent",
        "regions": wanted,
        "cases_evaluated": len(cases),
        "positives": positives,
        "negatives": negatives,
        "precision": precision,
        "recall": recall,
        "mrr": mrr,
        "hit_at_1": round(hit1 / positives, 4) if positives else 0.0,
        "hit_at_5": round(hit5 / positives, 4) if positives else 0.0,
        "hit_at_10": round(hit10 / positives, 4) if positives else 0.0,
        "negative_false_positive_rate": round(neg_fp / negatives, 4) if negatives else 0.0,
        "by_region": by_region,
        "by_category": by_category,
        "by_script": by_script,
        "details": details,
    }
