"""Routing serve-path selector (CURRENT + opt-in package path).

Default remains PostGIS-backed ``RoutingService``. When
``MERIDIAN_ROUTING_FROM_PACKAGE=1`` and the generation has
``stats.package``, routes use ``OfflineRoutingService.from_generation``
(content-addressed object store). Snapping then uses the package planar
index — differences vs PostGIS snap are disclosed in offline warnings.
"""
from __future__ import annotations

import os

from . import package
from .offline import OfflineRoutingService
from .service import RoutingService, _gen


def from_package_enabled() -> bool:
    return os.environ.get("MERIDIAN_ROUTING_FROM_PACKAGE", "").strip() in (
        "1", "true", "yes", "on")


def route(conn, coordinates, *, profile: str = "car",
          objective: str = "fastest", generation_id=None, store=None,
          **kwargs) -> dict:
    """Route via package when enabled and published; else online service."""
    gid = _gen(conn, generation_id)
    if gid and from_package_enabled():
        try:
            pkg = package.package_record(conn, gid)
        except ValueError:
            pkg = None
        if pkg and pkg.get("key"):
            offline = OfflineRoutingService.from_generation(
                conn, gid, store=store)
            try:
                out = offline.route(coordinates, profile=profile,
                                    objective=objective, **kwargs)
            finally:
                offline.close()
            out.setdefault("serve_path", "package")
            return out
    online = RoutingService(conn)
    out = online.route(coordinates, profile=profile, objective=objective,
                       generation_id=gid, **kwargs)
    out.setdefault("serve_path", "postgis")
    return out
