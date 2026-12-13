"""Tiny hand-built graphs for sparse routing differential tests.

Does not invent production road data. Fixtures are explicit topology
for unit tests of one-way, disconnected, and turn-restriction cases.
"""
from __future__ import annotations

from typing import Any


def line_bidirectional() -> dict[str, Any]:
    """Three nodes on a straight WGS84 line; both edges oneway=no."""
    nodes = [
        [0, -75.50, 39.70],
        [1, -75.49, 39.70],
        [2, -75.48, 39.70],
    ]
    edges = [
        _edge(0, 0, 1, [[-75.50, 39.70], [-75.49, 39.70]], "no"),
        _edge(1, 1, 2, [[-75.49, 39.70], [-75.48, 39.70]], "no"),
    ]
    return {"nodes": nodes, "edges": edges, "restrictions": []}


def line_forward_only() -> dict[str, Any]:
    """Same geometry as ``line_bidirectional`` with asserted forward oneway."""
    doc = line_bidirectional()
    for e in doc["edges"]:
        e["oneway"] = "yes"
    return doc


def two_components() -> dict[str, Any]:
    """Two disconnected edges — routes across components must fail."""
    nodes = [
        [0, -75.50, 39.70],
        [1, -75.49, 39.70],
        [10, -70.00, 40.00],
        [11, -69.99, 40.00],
    ]
    edges = [
        _edge(0, 0, 1, [[-75.50, 39.70], [-75.49, 39.70]], "no"),
        _edge(10, 10, 11, [[-70.00, 40.00], [-69.99, 40.00]], "no"),
    ]
    return {"nodes": nodes, "edges": edges, "restrictions": []}


def high_latitude_line() -> dict[str, Any]:
    """Short east-west line near 75°N for polar-stress routing samples."""
    nodes = [
        [0, -40.00, 75.00],
        [1, -39.90, 75.00],
        [2, -39.80, 75.00],
    ]
    edges = [
        _edge(0, 0, 1, [[-40.00, 75.00], [-39.90, 75.00]], "no"),
        _edge(1, 1, 2, [[-39.90, 75.00], [-39.80, 75.00]], "no"),
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "restrictions": [],
        "note": "High-latitude fixture — planar snap stress; not Arctic roads.",
    }


def turn_restriction_t() -> dict[str, Any]:
    """T-junction with an explicit no_left_turn restriction record."""
    nodes = [
        [0, 0.0, 0.0],
        [1, 0.001, 0.0],
        [2, 0.001, 0.001],
        [3, 0.002, 0.0],
    ]
    edges = [
        _edge(0, 0, 1, [[0.0, 0.0], [0.001, 0.0]], "no"),
        _edge(1, 1, 2, [[0.001, 0.0], [0.001, 0.001]], "no"),
        _edge(2, 1, 3, [[0.001, 0.0], [0.002, 0.0]], "no"),
    ]
    restrictions = [
        [1, 0, 1, "no_left_turn"],  # via node 1, in edge 0, out edge 1
    ]
    return {"nodes": nodes, "edges": edges, "restrictions": restrictions}


def _edge(eid, a, b, coords, oneway: str) -> dict:
    return {
        "edge_id": eid,
        "from_node": a,
        "to_node": b,
        "coords": coords,
        "length_m": 85.0,
        "road_class": "S1400",
        "road_kind": "road",
        "name": f"E{eid}",
        "oneway": oneway,
        "access_vehicle": "yes",
        "access_bicycle": "unknown",
        "access_foot": "unknown",
        "maxspeed_kmh": None,
        "surface": None,
        "toll": None,
        "source_feature_id": None,
        "licence_domain": "open",
    }


def catalogue() -> dict:
    """List available sparse fixtures for verification harnesses."""
    return {
        "fixtures": [
            {"id": "line_bidirectional", "builder": "line_bidirectional"},
            {"id": "line_forward_only", "builder": "line_forward_only"},
            {"id": "two_components", "builder": "two_components"},
            {"id": "high_latitude_line", "builder": "high_latitude_line"},
            {"id": "turn_restriction_t", "builder": "turn_restriction_t"},
        ],
        "note": (
            "Hand-built sparse fixtures for differential tests — not "
            "production coverage and not invented real-world roads."
        ),
    }
