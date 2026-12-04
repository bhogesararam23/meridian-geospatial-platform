"""Pipeline definitions: registered dataset -> canonical proposals.

Stage activities are idempotent by construction: they reuse the
dedup constraints of the underlying stores (source_records, proposals,
candidate_matches, quality_assessments, releases).
"""
from __future__ import annotations

import json
from pathlib import Path

from ..workflow.engine import StageDef
from . import stages


def default_pipelines() -> dict[str, list[StageDef]]:
    downstream = [
        StageDef("map", stages.map_records, max_attempts=3),
        StageDef("match", stages.match_entities, max_attempts=3),
        StageDef("quality", stages.assess_quality, max_attempts=2),
        StageDef("propose", stages.submit_proposals, max_attempts=3),
        StageDef("verify", stages.verify_proposals, max_attempts=2),
        StageDef("decide", stages.decide_proposals, max_attempts=2),
    ]
    return {
        # GEO-0011 M9-C: region-bounded promotion of bulk-staged data
        # through the same governed stages (rights + policy gates intact)
        "promote_region": [
            StageDef("extract", stages.materialize_region_stage,
                     max_attempts=2),
        ] + downstream,
        "ingest_dataset": [
            StageDef("acquire", stages.acquire, max_attempts=3),
            StageDef("extract", stages.extract, max_attempts=3),
            StageDef("map", stages.map_records, max_attempts=3),
            StageDef("match", stages.match_entities, max_attempts=3),
            StageDef("quality", stages.assess_quality, max_attempts=2),
            StageDef("propose", stages.submit_proposals, max_attempts=3),
            StageDef("verify", stages.verify_proposals, max_attempts=2),
            StageDef("decide", stages.decide_proposals, max_attempts=2),
        ],
    }


def tile_pipelines() -> dict:
    """GEO-0006 tile-build workflows (lazy import keeps M3 deps light)."""
    from ..tile.jobs import TILE_PIPELINES
    return TILE_PIPELINES


def build_engine(conn):
    from ..workflow.engine import Engine
    from ..search.jobs import search_pipelines
    from ..routing.jobs import routing_pipelines
    from ..raster.jobs import RASTER_PIPELINES
    from ..ingest.refresh import refresh_pipelines
    e = Engine(conn)
    for kind, defs in {**default_pipelines(), **tile_pipelines(),
                       **search_pipelines(), **routing_pipelines(),
                       **RASTER_PIPELINES, **refresh_pipelines()}.items():
        e.register_pipeline(kind, defs)
    return e
