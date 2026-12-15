"""GEO-0011 M9-E: the tile partition's dominant cost was constructing a
pyproj Transformer once PER FEATURE (4.2 ms each = 96 % of a partition at
114k features, ~645 s repeated for every zoom).

Issue #33: per-vertex Python callbacks in projection replaced by
``shapely.transform`` + one vectorised pyproj call per geometry part."""
import math
import threading
import unittest
from unittest import mock

import pyproj
from shapely.geometry import Polygon

from meridian.tile import geom as tgeom
from meridian.tile.matrix import MATRICES


def _pt(lon, lat, i=0):
    return {"type": "Feature", "properties": {"entity_class": "place",
                                              "i": i},
            "geometry": {"type": "Point", "coordinates": [lon, lat]}}


class TransformerCacheTest(unittest.TestCase):
    def test_transformer_is_built_once_not_per_feature(self):
        m = MATRICES["webmerc"]
        tgeom._tl.__dict__.clear()
        real = pyproj.Transformer.from_crs
        calls = []

        def counting(*a, **kw):
            calls.append(a)
            return real(*a, **kw)
        feats = [_pt(8.0 + i / 100, 46.0 + i / 100, i) for i in range(200)]
        with mock.patch.object(pyproj.Transformer, "from_crs", counting):
            out = [tgeom.prepare_feature(f, m) for f in feats]
        self.assertEqual(len(out), 200)
        self.assertLessEqual(len(calls), 1, f"{len(calls)} transformers")

    def test_projection_identical_to_a_fresh_transformer(self):
        m = MATRICES["webmerc"]
        t = real = pyproj.Transformer.from_crs(m.lonlat_crs, m.proj_crs,
                                               always_xy=True)
        for lon, lat in [(8.54, 47.37), (-179.9, -60.0), (139.69, 35.69),
                         (0.0, 0.0), (174.0, -41.0)]:
            pf = tgeom.prepare_feature(_pt(lon, lat), m)
            x, y = t.transform(lon, lat)
            self.assertAlmostEqual(pf.geom_proj.x, x, places=6)
            self.assertAlmostEqual(pf.geom_proj.y, y, places=6)

    def test_cache_is_per_thread(self):
        """pyproj transformers are not thread-safe: each thread must get
        its own instance."""
        m = MATRICES["webmerc"]
        seen = []

        def work():
            tgeom.prepare_feature(_pt(8, 46), m)
            seen.append(tgeom._transformer(m.lonlat_crs, m.proj_crs))   # keep alive: id() of a freed object can be reused
        ts = [threading.Thread(target=work) for _ in range(3)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len({id(t) for t in seen}), 3)

    def test_lonlat_to_proj_uses_cached_transformer(self):
        m = MATRICES["webmerc"]
        tgeom._tl.__dict__.clear()
        real = pyproj.Transformer.from_crs
        calls = []

        def counting(*a, **kw):
            calls.append(a)
            return real(*a, **kw)

        with mock.patch.object(pyproj.Transformer, "from_crs", counting):
            m.lonlat_to_proj(8.0, 46.0)
            m.lonlat_to_proj(9.0, 47.0)
        self.assertLessEqual(len(calls), 1, f"{len(calls)} transformers")

    def test_vectorised_projection_matches_scalar_callback(self):
        """Dense polygon: array path must match the old per-vertex callback."""
        m = MATRICES["webmerc"]
        t = pyproj.Transformer.from_crs(m.lonlat_crs, m.proj_crs, always_xy=True)
        ring = [(math.cos(i / 100) * 10 + 8, math.sin(i / 100) * 5 + 46)
                for i in range(20000)]
        ring.append(ring[0])
        g = Polygon(ring)

        def _per_vertex(x, y, z=None):
            xx, yy = t.transform(x, y)
            return (xx, yy) if z is None else (xx, yy, z)

        from shapely.ops import transform as ops_transform
        scalar = ops_transform(_per_vertex, g)
        vector = tgeom._to_projected(g, m)
        self.assertTrue(scalar.equals_exact(vector, 1e-6))


if __name__ == "__main__":
    unittest.main()
