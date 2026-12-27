"""Typed contracts for Meridian Python SDK catalogue and search responses.

These TypedDicts document public gateway payloads and match the TypeScript
SDK field names. Runtime responses remain plain dicts decoded from JSON;
extra keys are preserved rather than stripped, so transparency fields stay
visible to callers.

This module does not invent live API results. Missing keys stay missing.
"""
from __future__ import annotations

from typing import Any, TypedDict


class DatasetLicencePermissions(TypedDict, total=False):
    redistribution: str
    commercial_use: str
    share_alike: str


class DatasetLicenceVerification(TypedDict, total=False):
    status: str
    evaluated_at: str | None
    observed_at: str | None
    rule_version: str | None


class DatasetLicence(TypedDict, total=False):
    name: str | None
    spdx_id: str | None
    licence_url: str | None
    attribution: str | None
    restrictions: list[str]
    permissions: DatasetLicencePermissions
    verification: DatasetLicenceVerification


class DatasetDates(TypedDict, total=False):
    published: str | None
    last_updated: str | None
    licence_evaluated: str | None


class DatasetStaleness(TypedDict, total=False):
    """Cadence classification from registered dates. ``probe`` is never a
    fabricated success value."""
    status: str
    age_days: float | None
    threshold_days: int | None
    warning: str | None
    observed_at: str | None
    cadence: str | None
    probe: str
    note: str


class DatasetInfo(TypedDict, total=False):
    """One public catalogue dataset. ``dataset_id`` is always present on
    gateway responses; other fields may be omitted by older stacks.

    ``independently_verified`` is true only when a card records independent
    review. Registry licence status ``verified`` is not that claim.
    """
    dataset_id: str
    provider_id: str
    title: str
    category: str
    version: str | None
    admission_status: str
    licence_domain: str
    independently_verified: bool
    redistributable: bool
    known_limitations: list[str]
    dates: DatasetDates
    licence: DatasetLicence
    staleness: DatasetStaleness
    active_releases: int
    coverage: Any
    quality: Any
    provider: str | None


class DatasetCatalogue(TypedDict):
    datasets: list[DatasetInfo]


TRANSPARENCY_FIELDS = (
    "licence",
    "independently_verified",
    "known_limitations",
    "dates",
    "staleness",
)

# Keys emitted by meridian.search.geocode._shape_result (search/geocode hits).
GEOCODE_HIT_FIELDS = (
    "entity_id",
    "public_id",
    "name",
    "matched_name",
    "feature_type",
    "entity_class",
    "admin1",
    "admin2",
    "precision",
    "confidence",
    "coordinate",
    "bbox",
    "address",
    "hierarchy",
    "category",
    "categories",
    "population",
    "country_code",
    "attribution",
    "licence_domains",
    "score",
)

# Keys currently emitted by meridian.search.geocode.autocomplete suggestions.
# ``admin2`` is omitted by that query today; the TypedDict keeps it optional
# so callers can read the field if a later stack includes it.
AUTOCOMPLETE_SUGGESTION_FIELDS = (
    "doc_id",
    "entity_id",
    "public_id",
    "name",
    "display_name",
    "feature_type",
    "country_code",
    "locality",
    "admin1",
    "entity_class",
    "population",
    "matched_on",
    "lang",
    "script",
    "coordinate",
)


class GeocodeCoordinate(TypedDict, total=False):
    lon: float
    lat: float


class GeocodeBBox(TypedDict, total=False):
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float


class MatchedName(TypedDict, total=False):
    """Name claim that actually matched the query.

    Live ``_shape_result`` emits this object (or ``null``). Older stacks
    may still send a bare string; callers should accept both.
    """
    name: str
    kind: str | None
    lang: str | None
    script: str | None


class GeocodeHit(TypedDict, total=False):
    """One search/geocode hit as shaped by ``_shape_result``.

    ``admin1`` / ``admin2`` are admin names, not codes. Codes live on
    ``hierarchy`` when present. ``matched_name`` is the ranked name
    object from the search index, not necessarily the display ``name``.
    """
    entity_id: str
    public_id: str
    name: str
    matched_name: str | MatchedName | None
    feature_type: str
    entity_class: str | None
    admin1: str | None
    admin2: str | None
    precision: str
    confidence: str
    coordinate: GeocodeCoordinate | None
    bbox: GeocodeBBox | None
    address: str | None
    hierarchy: dict[str, Any]
    category: str | None
    categories: list[str]
    population: int | None
    country_code: str | None
    attribution: dict[str, Any]
    licence_domains: list[str]
    score: float
    distance_m: float
    contained: bool
    generation_id: str


class SearchResponse(TypedDict, total=False):
    generation_id: str | None
    query: str | None
    results: list[GeocodeHit]
    warnings: list[str]
    fields: dict[str, Any]
    conflicts: list[Any]
    lat: float
    lon: float
    generation_ids: list[str]
    failed_generation_ids: list[str]


class AutocompleteSuggestion(TypedDict, total=False):
    """One ``/v1/autocomplete`` suggestion.

    Live autocomplete currently includes ``entity_class`` and ``admin1``.
    ``admin2`` is typed optionally; this stack's autocomplete query does
    not select ``admin2_name``.
    """
    doc_id: str
    entity_id: str
    public_id: str
    name: str
    display_name: str
    feature_type: str
    country_code: str | None
    locality: str | None
    admin1: str | None
    admin2: str | None
    entity_class: str | None
    population: int | None
    matched_on: str
    lang: str | None
    script: str | None
    coordinate: GeocodeCoordinate | None
    generation_id: str


class AutocompleteResponse(TypedDict, total=False):
    generation_id: str | None
    query: str | None
    suggestions: list[AutocompleteSuggestion]
    warnings: list[str]
    generation_ids: list[str]
    failed_generation_ids: list[str]


class CoverageSearchScope(TypedDict, total=False):
    status: str
    documents: int
    scope: str
    scopes: list[str]


class CoverageDimensionCounts(TypedDict, total=False):
    state: str
    entity_count: int
    search_doc_count: int
    staged_count: int
    documents: int
    address_count: int
    edge_count: int
    tileset_count: int
    tile_count: int
    published_datasets: int
    independently_verified_datasets: int


class CoverageDimensions(TypedDict, total=False):
    administrative: CoverageDimensionCounts
    search: CoverageDimensionCounts
    streets_and_addresses: CoverageDimensionCounts
    buildings: CoverageDimensionCounts
    roads_and_routing: CoverageDimensionCounts
    vector_tiles: CoverageDimensionCounts
    raster: CoverageDimensionCounts
    provenance: CoverageDimensionCounts


class CoverageCadenceDataset(TypedDict, total=False):
    dataset_id: str
    status: str
    observed_at: str | None
    cadence: str | None
    probe: str


class CoverageCadenceFreshness(TypedDict, total=False):
    """Cadence classification from registered dates. ``probe`` is not a live check."""
    status: str
    summary: dict[str, int]
    datasets: list[CoverageCadenceDataset]
    note: str


class CoverageSnapshotDataset(TypedDict, total=False):
    dataset_id: str
    state: str
    last_check: str | None


class CoverageSnapshotFreshness(TypedDict, total=False):
    """Latest recorded snapshot checks. Missing probes stay unknown, not current."""
    status: str
    datasets: list[CoverageSnapshotDataset]
    summary: dict[str, int]
    note: str


class CoverageFreshness(TypedDict, total=False):
    cadence: CoverageCadenceFreshness
    snapshots: CoverageSnapshotFreshness


class CoverageReport(TypedDict, total=False):
    """``GET /v1/data/coverage`` payload, including measured dimensions."""
    vector_tiles: list[dict[str, Any]]
    raster_tiles: list[dict[str, Any]]
    routing: dict[str, Any] | None
    search: CoverageSearchScope | None
    states_vocabulary: list[str]
    dimensions: CoverageDimensions
    known_gaps: list[str]
    freshness: CoverageFreshness


def transparency_view(dataset: dict) -> dict:
    """Return the public transparency subset of a dataset dict.

    Missing fields stay missing — values are not filled in.
    """
    if not isinstance(dataset, dict):
        return {}
    out: dict[str, Any] = {}
    if "dataset_id" in dataset:
        out["dataset_id"] = dataset["dataset_id"]
    licence = dataset.get("licence")
    if isinstance(licence, dict):
        out["licence"] = {
            "name": licence.get("name"),
            "spdx_id": licence.get("spdx_id"),
            "attribution": licence.get("attribution"),
            "verification": licence.get("verification"),
        }
    if "independently_verified" in dataset:
        out["independently_verified"] = dataset["independently_verified"]
    if "known_limitations" in dataset:
        out["known_limitations"] = dataset["known_limitations"]
    if "dates" in dataset:
        out["dates"] = dataset["dates"]
    if "staleness" in dataset:
        out["staleness"] = dataset["staleness"]
    return out
