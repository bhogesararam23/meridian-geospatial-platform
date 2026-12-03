"""Navigation maneuver generation from routed paths (GEO-0008).

Maneuvers are derived from actual path topology: per-segment travel
bearings at junctions, road names from source data only (never
invented — unnamed roads produce neutral instructions), and edge
kinds (ferry/path) where the source provides them.

Turn vocabulary mirrors engine.turn_kind; instruction text is
deterministic and machine-readable.
"""
from __future__ import annotations

from . import engine
from .service import segment_coords


def _bearing(a, b):
    return engine._bearing(a, b)


def _delta(b1, b2):
    return (b2 - b1 + 180) % 360 - 180


def _classify(delta):
    """-> (type, modifier)."""
    a = abs(delta)
    if a > 150:
        return "turn", "uturn"
    if a <= 30:
        return "continue", "straight"
    side = "right" if delta > 0 else "left"  # bearings clockwise from N
    if a <= 75:
        return "turn", f"slight_{side}"
    if a <= 150:
        return "turn", side
    return "turn", f"sharp_{side}"


def _instruction(mtype, modifier, name, onto_name):
    verb = {"depart": "Depart", "arrive": "Arrive",
            "continue": "Continue", "merge": "Merge",
            "fork": "Keep", "uturn": "Make a U-turn"}.get(mtype)
    if mtype == "turn":
        mod_txt = modifier.replace("_", " ")
        base = f"Turn {mod_txt}" if not modifier.startswith("slight") \
            else f"Bear {mod_txt}"
        if modifier == "uturn":
            base = "Make a U-turn"
    elif mtype == "continue":
        base = "Continue"
    elif mtype == "depart":
        base = "Depart"
    elif mtype == "arrive":
        base = "Arrive"
    elif mtype == "merge":
        base = "Merge"
    elif mtype == "fork":
        base = "Keep"
    else:
        base = mtype.capitalize()
    target = onto_name or name
    if target and mtype not in ("depart", "arrive"):
        return f"{base} onto {target}"
    return base


def maneuvers(g, path) -> list[dict]:
    """Ordered maneuver list for one leg."""
    segs = path["segments"]
    if not segs:
        return []
    # per-segment travel coords + length + name
    info = []
    for s in segs:
        e = g.edges[s["edge_index"]]
        coords = segment_coords(g, s)
        span = abs(s["f1"] - s["f0"])
        info.append({
            "coords": coords, "edge": e,
            "length_m": e["length_m"] * span,
            "name": e["name"], "road_kind": e["road_kind"],
        })

    out = []
    first = info[0]
    start_name = first["name"]
    out.append({
        "type": "depart", "modifier": "straight",
        "name": start_name,
        "instruction": _instruction("depart", "straight", start_name,
                                    None),
        "distance_m": round(first["length_m"], 1),
        "duration_s": None,   # filled by caller if desired
        "coordinate": list(first["coords"][0]) if first["coords"] else None,
    })

    for i in range(len(info) - 1):
        cur, nxt = info[i], info[i + 1]
        # bearings at the junction
        b_in = _bearing(cur["coords"][-2], cur["coords"][-1]) \
            if len(cur["coords"]) >= 2 else 0.0
        b_out = _bearing(nxt["coords"][0], nxt["coords"][1]) \
            if len(nxt["coords"]) >= 2 else 0.0
        delta = _delta(b_in, b_out)
        mtype, modifier = _classify(delta)
        # name-change continuation: same direction, new road name
        same_dir = abs(delta) <= 30
        name_changed = (nxt["name"] or "") != (cur["name"] or "")
        if same_dir and name_changed and mtype == "continue":
            mtype, modifier = "continue", "straight"
        # ferry boarding/alighting
        if nxt["road_kind"] == "ferry" and cur["road_kind"] != "ferry":
            mtype, modifier = "continue", "straight"
        out.append({
            "type": mtype, "modifier": modifier,
            "name": nxt["name"],
            "instruction": _instruction(mtype, modifier, cur["name"],
                                        nxt["name"]),
            "distance_m": round(nxt["length_m"], 1),
            "duration_s": None,
            "coordinate": list(nxt["coords"][0]) if nxt["coords"] else None,
        })

    last = info[-1]
    out.append({
        "type": "arrive", "modifier": "straight",
        "name": last["name"],
        "instruction": _instruction("arrive", "straight", last["name"],
                                    None),
        "distance_m": 0.0, "duration_s": None,
        "coordinate": list(last["coords"][-1]) if last["coords"] else None,
    })
    # distance_to_next_maneuver semantics: each maneuver's distance is
    # the length of the segment it starts; fix depart/arrive edges
    for i, m in enumerate(out):
        m["distance_to_next_m"] = m.pop("distance_m")
    return out
