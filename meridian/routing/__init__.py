"""Meridian routing subsystem (GEO-0008 / M6).

Native Postgres-backed routing graph: versioned generations of
directed road edges built from licensed source features, queried by an
in-process A*/Dijkstra engine with dynamic costing profiles.
"""
