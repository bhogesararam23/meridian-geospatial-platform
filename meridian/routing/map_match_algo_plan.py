"""Map-matching algorithm comparison planning (research).

Schedules offline QC comparisons across caller-supplied match payloads
(e.g. greedy vs HMM/Viterbi). Does not invent GPS traces or claim a
production algorithm winner.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from . import map_match_qc as MM


KNOWN_ALGOS = ("greedy", "hmm", "viterbi", "custom")


def plan_algorithm_bakeoff(
        *,
        cases: Sequence[Mapping],
        algorithms: Sequence[str] = ("greedy", "viterbi"),
) -> dict:
    """Plan a bakeoff over named algorithms and fixture case ids.

    Each case: ``{case_id, payloads: {algo: map_match_result}}``.
    Missing payloads are recorded as gaps — never synthesized.
    """
    algos = []
    for a in algorithms:
        name = str(a).strip().lower()
        if not name:
            continue
        if name not in KNOWN_ALGOS and name != "custom":
            # Allow custom labels but flag them.
            pass
        algos.append(name)
    if len(algos) < 2:
        raise ValueError("at least two algorithms required for a bakeoff")

    planned = []
    gaps = []
    for case in cases:
        if not isinstance(case, Mapping):
            continue
        cid = str(case.get("case_id") or case.get("id") or "").strip()
        if not cid:
            gaps.append({"reason": "missing_case_id"})
            continue
        payloads = case.get("payloads") or {}
        if not isinstance(payloads, Mapping):
            gaps.append({"case_id": cid, "reason": "payloads_not_mapping"})
            continue
        available = {
            a: payloads[a] for a in algos
            if a in payloads and isinstance(payloads[a], Mapping)
        }
        missing = [a for a in algos if a not in available]
        if missing:
            gaps.append({"case_id": cid, "missing_algorithms": missing})
        if len(available) < 2:
            continue
        planned.append({
            "case_id": cid,
            "algorithms": sorted(available.keys()),
            "compare_pairs": [
                {"a": algos[i], "b": algos[j]}
                for i in range(len(algos))
                for j in range(i + 1, len(algos))
                if algos[i] in available and algos[j] in available
            ],
        })
    return {
        "ok": True,
        "algorithms": algos,
        "case_count": len(planned),
        "cases": planned,
        "gaps": gaps,
        "gap_count": len(gaps),
        "executed": False,
        "note": (
            "Bakeoff plan only — execute with score_bakeoff after supplying "
            "real map_match payloads; does not invent traces."
        ),
    }


def score_bakeoff(
        *,
        payloads_by_case: Mapping[str, Mapping[str, Mapping]],
        algorithms: Sequence[str] | None = None,
) -> dict:
    """Compare map_match QC summaries across algorithms per case."""
    rows = []
    algos = list(algorithms) if algorithms else None
    for cid, by_algo in payloads_by_case.items():
        if not isinstance(by_algo, Mapping):
            continue
        names = algos or sorted(by_algo.keys())
        summaries = {}
        for a in names:
            raw = by_algo.get(a)
            if not isinstance(raw, Mapping):
                continue
            # Accept raw match or pre-summarized QC.
            if "match_fraction" in raw or "snap_p50_m" in raw:
                summaries[a] = dict(raw)
            else:
                summaries[a] = MM.summarize_map_match(raw)
        if len(summaries) < 2:
            continue
        ordered = sorted(summaries.items())
        baseline_name, baseline = ordered[0]
        comps = []
        for name, summ in ordered[1:]:
            comps.append({
                "baseline": baseline_name,
                "challenger": name,
                "delta_match_fraction": (
                    (summ.get("match_fraction") or 0)
                    - (baseline.get("match_fraction") or 0)
                ),
                "baseline_summary": baseline,
                "challenger_summary": summ,
            })
        rows.append({
            "case_id": str(cid),
            "algorithms": sorted(summaries.keys()),
            "comparisons": comps,
        })
    return {
        "ok": True,
        "case_count": len(rows),
        "cases": rows,
        "winner": None,
        "note": (
            "QC comparison only — winner stays null; choose production "
            "algorithm with regional evidence and owner review."
        ),
    }
