"""spatial_outlier flags misplaced source records without altering them."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.quality.engine import (  # noqa: E402
    OUTLIER_MIN_RECORDS,
    QualityEngine,
    spatial_outliers,
)


def _grid(lon0: float, lat0: float, width: float = 6.0, n: int = 400):
    """n points spread evenly over a width x width degree square."""
    side = int(n ** 0.5)
    return [(f"g{i}", lon0 + width * (i % side) / side,
             lat0 + width * (i // side) / side) for i in range(side * side)]


class SpatialOutlierTest(unittest.TestCase):
    def test_sign_error_and_wrong_country_are_found(self):
        points = [*_grid(103, 10), ("sign", -105.0, 12.0), ("south", 105.0, -30.0)]
        self.assertEqual(spatial_outliers(points), ["sign", "south"])

    def test_offshore_territory_within_one_width_is_not_flagged(self):
        self.assertEqual(
            spatial_outliers([*_grid(103, 10), ("island", 114.0, 9.0)]), [])

    def test_small_country_gets_the_minimum_margin(self):
        body = _grid(6.0, 49.5, width=0.5)
        self.assertEqual(spatial_outliers([*body, ("near", 10.0, 50.0)]), [])
        self.assertEqual(
            spatial_outliers([*body, ("far", 13.0, 50.0)]), ["far"])

    def test_country_across_the_antimeridian_stays_whole(self):
        body = [(i, (lon + 180) % 360 - 180, lat)
                for i, lon, lat in _grid(172, -45, width=10)]
        self.assertTrue(any(p[1] < 0 for p in body))
        self.assertEqual(spatial_outliers([*body, ("isle", -176.5, -44.0)]), [])
        self.assertEqual(
            spatial_outliers([*body, ("wrong", 10.0, -44.0)]), ["wrong"])

    def test_too_few_records_gives_no_verdict(self):
        few = _grid(103, 10)[:OUTLIER_MIN_RECORDS - 2]
        self.assertEqual(spatial_outliers([*few, ("sign", -105.0, 12.0)]), [])

    def test_rule_warns_and_names_the_source_records(self):
        def rec(i, lon, lat, crs="EPSG:4326"):
            return {"source_native_id": i, "source_crs": crs,
                    "geometry_wkb": struct.pack("<BIdd", 1, 1, lon, lat)}
        body = [rec(*p) for p in _grid(103, 10)]
        engine = QualityEngine(conn=None)
        outcome, evidence = engine._r_spatial_outliers(
            [*body, rec("bad", -105.0, 12.0),
             rec("projected", 600000.0, 1200000.0, crs="EPSG:32648")])
        self.assertEqual(outcome, "warning")
        self.assertEqual(evidence["examples"], ["bad"])
        self.assertEqual(evidence["records_checked"], len(body) + 1)
        self.assertEqual(engine._r_spatial_outliers(body)[0], "pass")


if __name__ == "__main__":
    unittest.main()
