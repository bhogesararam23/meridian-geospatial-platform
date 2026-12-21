"""Meridian search & geocoding (GEO-0007 / M5).

Derived, rebuildable gazetteer index pinned to canonical releases.
Search documents never mutate canonical truth; generations are
immutable and activated atomically.
"""
from .independent_eval import evaluate_search, load_independent_dataset  # noqa: F401
