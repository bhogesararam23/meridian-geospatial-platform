"""Reproducible API / search evaluation fixtures for external developers.

Builds fixture case documents compatible with ``meridian.search.relevance_eval``
and related offline evaluators. Does not call live Meridian APIs.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


def search_relevance_case(
        *,
        query_id: str,
        expected_ids: Sequence[str],
        ranked_ids: Sequence[str],
        query: str | None = None,
) -> dict[str, Any]:
    """One search relevance fixture case."""
    return {
        "query_id": str(query_id),
        "query": query,
        "expected_ids": [str(x) for x in expected_ids],
        "results": [{"entity_id": str(x)} for x in ranked_ids],
    }


def autocomplete_case(
        *,
        query_id: str,
        query: str,
        expected_ids: Sequence[str],
        suggestion_ids: Sequence[str],
) -> dict[str, Any]:
    return {
        "query_id": str(query_id),
        "query": str(query),
        "expected_ids": [str(x) for x in expected_ids],
        "suggestions": [{"entity_id": str(x)} for x in suggestion_ids],
    }


def reverse_case(
        *,
        query_id: str,
        lon: float,
        lat: float,
        expected_ids: Sequence[str],
        ranked_ids: Sequence[str],
) -> dict[str, Any]:
    return {
        "query_id": str(query_id),
        "lon": float(lon),
        "lat": float(lat),
        "expected_ids": [str(x) for x in expected_ids],
        "results": [{"entity_id": str(x)} for x in ranked_ids],
    }


def suite_document(
        cases: Sequence[Mapping[str, Any]],
        *,
        suite_id: str = "local",
        kind: str = "search_relevance",
) -> dict[str, Any]:
    """Wrap cases for CLI ``search-relevance --cases-json``."""
    return {
        "suite_id": suite_id,
        "kind": kind,
        "case_count": len(cases),
        "cases": [dict(c) for c in cases],
        "note": (
            "SDK fixture document — offline evaluation only; not live "
            "traffic and not a production quality claim."
        ),
    }
