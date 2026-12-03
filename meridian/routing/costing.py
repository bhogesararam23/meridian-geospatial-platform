"""Routing profiles and dynamic costing (GEO-0008).

Costing model version: meridian-costing/1.0.

Speeds are ESTIMATES derived from road class when the source carries
no speed data (TIGER/Line has none). They are labelled estimates in
every response via `costing.speed_source='estimated'` and are never
presented as measured or posted limits. `maxspeed_kmh` on an edge, when
a source actually provides it, always overrides the class estimate.

Access fields are tri-state: 'yes' | 'no' | 'private' | 'unknown'.
'unknown' is treated as traversable (the source simply lacks the
tag) — responses warn that access restrictions may be incomplete.
"""
from __future__ import annotations

COSTING_VERSION = "meridian-costing/1.0"

# Estimated free-flow speeds km/h by TIGER MTFCC road class.
# Sources without speed data get class estimates; unknown classes get
# the conservative 'other' rate.
CAR_SPEEDS = {
    "S1100": 105.0,   # primary highway
    "S1200": 90.0,    # secondary highway
    "S1400": 55.0,    # local neighborhood/rural road
    "S1500": 45.0,    # rural road
    "S1630": 60.0,    # ramp
    "S1640": 40.0,    # alley / other thoroughfare
    "S1710": 30.0,    # other/unknown thoroughfare
}
CAR_DEFAULT_SPEED = 40.0
# bicycle: class estimate scaled; motorways-equivalent classes penalised
BIKE_CLASS_FACTOR = {
    "S1100": 0.18, "S1200": 0.22, "S1400": 0.30,
    "S1500": 0.28, "S1630": 0.15, "S1640": 0.35,
}
BIKE_DEFAULT_FACTOR = 0.25
PEDESTRIAN_SPEED = 5.0          # km/h flat estimate
TURN_PENALTY_S = {"car": 6.0, "bicycle": 4.0, "pedestrian": 2.0}

PROFILES = {
    "car": {"access": "access_vehicle", "mode": "motor"},
    "bicycle": {"access": "access_bicycle", "mode": "soft"},
    "pedestrian": {"access": "access_foot", "mode": "soft"},
}


def edge_speed_kmh(profile: str, road_class: str,
                   maxspeed_kmh: float | None) -> float:
    """Estimated traversal speed for a profile on an edge."""
    if profile == "car":
        base = CAR_SPEEDS.get(road_class, CAR_DEFAULT_SPEED)
    elif profile == "bicycle":
        base = (CAR_SPEEDS.get(road_class, CAR_DEFAULT_SPEED)
                * BIKE_CLASS_FACTOR.get(road_class, BIKE_DEFAULT_FACTOR))
    elif profile == "pedestrian":
        return PEDESTRIAN_SPEED
    else:
        raise ValueError(f"unknown profile {profile!r}")
    if maxspeed_kmh:
        base = min(base, maxspeed_kmh)
    return max(base, 1.0)


def access_allowed(profile: str, value: str) -> bool:
    """Tri-state access: only explicit 'no'/'private' blocks.
    'unknown' traverses — sources without access tags cannot prove
    restriction; responses carry an uncertainty warning instead."""
    return value not in ("no", "private")


def traversable(profile: str, edge: dict) -> bool:
    """Static traversability ignoring direction."""
    p = PROFILES[profile]
    return access_allowed(profile, edge.get(p["access"], "unknown"))


def turn_penalty_s(profile: str) -> float:
    return TURN_PENALTY_S.get(profile, TURN_PENALTY_S["car"])
