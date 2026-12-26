"""Typed contracts for Meridian Python SDK catalogue responses.

These TypedDicts document the public ``GET /v1/data/datasets`` payload
and match the TypeScript ``DatasetInfo`` fields. Runtime responses remain
plain dicts decoded from JSON; extra keys are preserved rather than
stripped, so transparency fields stay visible to callers.

This module does not invent live API results.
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
    gateway responses; other fields may be omitted by older stacks."""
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
