"""Geographic correctness regression suite (offline — shapely only).

Covers the mandatory edge-case catalogue from GLOBAL_GEOMETRY_AND_CRS /
CANONICAL_GEOGRAPHIC_DATA_MODEL. These run without a database.
"""
import json
import unittest

from meridian.canonical.geometry import (
    GeometryInput, normalize_geometry, repair_geometry, cut_antimeridian,
    geojson_to_wkb, wkb_to_geojson, geometry_meta, CANONICAL_CRS,
)
from shapely.geometry import shape as shp_shape
from shapely import wkb as shapely_wkb


def gj(geom):
    return {"type": "Feature", "geometry": geom, "properties": {}}


class TestAxisOrder(unittest.TestCase):
    def test_munich_lon_lat_accepted(self):
        # Munich ~ (lon 11.58, lat 48.14). lon/lat order must be preserved.
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [11.58, 48.14]},
            payload_format="geojson", source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "valid")
        self.assertEqual(out.crs_status, "resolved")
        self.assertEqual(out.derivation, "direct")
        coords = wkb_to_geojson(out.geom_wkb)["coordinates"]
        self.assertAlmostEqual(coords[0], 11.58)
        self.assertAlmostEqual(coords[1], 48.14)

    def test_epsg4326_lat_lon_swapped(self):
        # Declared EPSG:4326 lat/lon: input (lat=48.14, lon=11.58) must swap.
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [48.14, 11.58]},
            payload_format="geojson", source_crs="EPSG:4326", axis_order="lat_lon"))
        self.assertEqual(out.derivation, "axis_swap")
        self.assertTrue(any("axis" in w.lower() or "swap" in w.lower()
                            for w in out.warnings) or out.derivation == "axis_swap")
        coords = wkb_to_geojson(out.geom_wkb)["coordinates"]
        self.assertAlmostEqual(coords[0], 11.58)  # lon first now
        self.assertAlmostEqual(coords[1], 48.14)

    def test_epsg4326_no_axis_evidence_assumes_spec_order(self):
        # EPSG:4326 without axis declaration -> official lat/lon applied.
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [48.14, 11.58]},
            payload_format="geojson", source_crs="EPSG:4326", axis_order=None))
        self.assertEqual(out.derivation, "axis_swap")
        coords = wkb_to_geojson(out.geom_wkb)["coordinates"]
        self.assertAlmostEqual(coords[0], 11.58)

    def test_crs84_no_axis_defaults_lonlat(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [11.58, 48.14]},
            payload_format="geojson", source_crs="OGC:CRS84", axis_order=None))
        self.assertEqual(out.derivation, "direct")
        self.assertEqual(out.axis_order, "lon_lat")


class TestCRSEdgeCases(unittest.TestCase):
    def test_unknown_crs_quarantined_not_silent(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [1, 2]},
            payload_format="geojson", source_crs=None, axis_order=None))
        self.assertEqual(out.crs_status, "unknown")
        self.assertEqual(out.validity, "invalid_quarantined")
        self.assertTrue(out.warnings)

    def test_unrecognized_crs_string_quarantined(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [1, 2]},
            payload_format="geojson", source_crs="ESRI:102003", axis_order=None))
        self.assertEqual(out.crs_status, "unknown")
        self.assertEqual(out.validity, "invalid_quarantined")

    def test_projected_crs_not_auto_transformed(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [1000, 2000]},
            payload_format="geojson", source_crs="EPSG:3857", axis_order="projected_xy"))
        self.assertEqual(out.crs_status, "quarantined")
        self.assertEqual(out.validity, "invalid_quarantined")
        self.assertIsNotNone(out.source_wkb)  # original preserved

    def test_height_type_recorded(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [1, 2, 100]},
            payload_format="geojson", source_crs="OGC:CRS84", axis_order="lon_lat",
            height_type="ellipsoidal"))
        self.assertEqual(out.height_type, "ellipsoidal")
        self.assertTrue(wkb_to_geojson(out.geom_wkb)["coordinates"][2] == 100)


class TestCoordinateBoundary(unittest.TestCase):
    """Issue #32: reject non-numeric coords and unclosed rings before Shapely coercion."""

    _CRS = dict(payload_format="geojson", source_crs="OGC:CRS84", axis_order="lon_lat")

    def test_boolean_coordinates_quarantined(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [True, False]},
            **self._CRS))
        self.assertEqual(out.validity, "invalid_quarantined")
        self.assertIn("boolean", out.validity_detail.lower())

    def test_string_coordinates_quarantined(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": ["10", "20"]},
            **self._CRS))
        self.assertEqual(out.validity, "invalid_quarantined")
        self.assertIn("string", out.validity_detail.lower())

    def test_unclosed_polygon_ring_quarantined(self):
        ring = [[0, 0], [10, 0], [10, 10], [0, 10]]  # first != last
        out = normalize_geometry(GeometryInput(
            payload={"type": "Polygon", "coordinates": [ring]},
            **self._CRS))
        self.assertEqual(out.validity, "invalid_quarantined")
        self.assertIn("not closed", out.validity_detail.lower())

    def test_invalid_coordinate_forms(self):
        cases = [
            ("bool lon", {"type": "Point", "coordinates": [True, 1.0]}),
            ("bool lat", {"type": "Point", "coordinates": [1.0, False]}),
            ("str lon", {"type": "Point", "coordinates": ["1", 2.0]}),
            ("str lat", {"type": "Point", "coordinates": [1.0, "2"]}),
            ("bool in line", {"type": "LineString", "coordinates": [[0, 0], [1, True]]}),
            ("str in multipoint", {"type": "MultiPoint", "coordinates": [[0, 0], ["1", 2]]}),
            ("unclosed exterior", {
                "type": "Polygon",
                "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]],
            }),
            ("unclosed hole", {
                "type": "Polygon",
                "coordinates": [
                    [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
                    [[2, 2], [4, 2], [4, 4], [2, 4]],
                ],
            }),
            ("unclosed multipolygon", {
                "type": "MultiPolygon",
                "coordinates": [[[[0, 0], [1, 0], [1, 1], [0, 1]]]],
            }),
        ]
        for label, geom in cases:
            with self.subTest(label):
                out = normalize_geometry(GeometryInput(payload=geom, **self._CRS))
                self.assertEqual(out.validity, "invalid_quarantined", label)
                self.assertTrue(out.validity_detail, label)

    def test_integer_coordinates_still_valid(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [10, 20]},
            **self._CRS))
        self.assertEqual(out.validity, "valid")


class TestValidity(unittest.TestCase):
    def test_bowtie_invalid_preserved(self):
        bowtie = {"type": "Polygon", "coordinates": [[[0,0],[2,2],[2,0],[0,2],[0,0]]]}
        out = normalize_geometry(GeometryInput(
            payload=bowtie, payload_format="geojson",
            source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "invalid_quarantined")
        self.assertIsNotNone(out.source_wkb)
        self.assertTrue(out.validity_detail)

    def test_empty_geometry_quarantined(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Polygon", "coordinates": []},
            payload_format="geojson", source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "invalid_quarantined")

    def test_multipolygon_valid(self):
        mp = {"type": "MultiPolygon", "coordinates": [
            [[[0,0],[1,0],[1,1],[0,1],[0,0]]],
            [[[5,5],[6,5],[6,6],[5,6],[5,5]]]]}
        out = normalize_geometry(GeometryInput(
            payload=mp, payload_format="geojson",
            source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "valid")
        self.assertEqual(geometry_meta(out.geom_wkb)["type"], "MultiPolygon")

    def test_repair_creates_derived_not_overwrite(self):
        bowtie = {"type": "Polygon", "coordinates": [[[0,0],[2,2],[2,0],[0,2],[0,0]]]}
        out = normalize_geometry(GeometryInput(
            payload=bowtie, payload_format="geojson",
            source_crs="OGC:CRS84", axis_order="lon_lat"))
        # repair operates on a copy; source_wkb still holds the bad original
        fixed_wkb, method = repair_geometry(out.source_wkb)
        fixed = shp_shape(shapely_wkb.loads(fixed_wkb))
        self.assertTrue(fixed.is_valid)
        self.assertIn("make_valid", method)

    def test_antipodal_geodesic_points_valid(self):
        # two points near-antipodal are still valid geometry (no geodesic
        # interpolation claim is made by the storage layer)
        out = normalize_geometry(GeometryInput(
            payload={"type": "LineString", "coordinates": [[0,0],[179.9,-0.1]]},
            payload_format="geojson", source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "valid")

    def test_antimeridian_extent_flagged(self):
        # polygon crossing antimeridian stored verbatim + noted
        poly = {"type": "Polygon", "coordinates": [[
            [179, -10], [-179, -10], [-179, 10], [179, 10], [179, -10]]]}
        out = normalize_geometry(GeometryInput(
            payload=poly, payload_format="geojson",
            source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "valid")
        # extent check: shapely sees it as ~358° wide -> note recorded
        self.assertTrue(out.notes or out.warnings)

    def test_antimeridian_edge_jump_flagged(self):
        # 340° span misses the >350° bbox check, but the 170->-170 edge
        # jump is still an uncut antimeridian crossing (review 2)
        out = normalize_geometry(GeometryInput(
            payload={"type": "LineString",
                     "coordinates": [[170, 0], [-170, 0]]},
            payload_format="geojson",
            source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "valid")
        self.assertTrue(any("antimeridian" in w for w in out.warnings))

    def test_cut_antimeridian_produces_world_clipped(self):
        poly = shp_shape({"type": "Polygon", "coordinates": [[
            [179, -10], [190, -10], [190, 10], [179, 10], [179, -10]]]})
        cut = cut_antimeridian(poly)
        minx, _, maxx, _ = cut.bounds
        self.assertLessEqual(maxx, 180.0)
        self.assertGreaterEqual(minx, -180.0)

    def test_geometry_collection_supported(self):
        gc = {"type": "GeometryCollection", "geometries": [
            {"type": "Point", "coordinates": [1, 2]},
            {"type": "LineString", "coordinates": [[0,0],[1,1]]}]}
        out = normalize_geometry(GeometryInput(
            payload=gc, payload_format="geojson",
            source_crs="OGC:CRS84", axis_order="lon_lat"))
        self.assertEqual(out.validity, "valid")

    def test_wkb_roundtrip(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [5, 50]},
            payload_format="geojson", source_crs="OGC:CRS84", axis_order="lon_lat"))
        back = wkb_to_geojson(out.geom_wkb)
        self.assertEqual(back["type"], "Point")
        self.assertEqual(back["coordinates"], [5.0, 50.0])

    def test_precision_preserved(self):
        out = normalize_geometry(GeometryInput(
            payload={"type": "Point", "coordinates": [13.405000000001, 52.520000000002]},
            payload_format="geojson", source_crs="OGC:CRS84", axis_order="lon_lat"))
        coords = wkb_to_geojson(out.geom_wkb)["coordinates"]
        self.assertAlmostEqual(coords[0], 13.405000000001, places=12)


class TestExtractionEdgeCases(unittest.TestCase):
    def test_csv_requires_columns(self):
        from meridian.extract.adapters import extract_csv
        with self.assertRaises(ValueError):
            extract_csv(b"a,b\n1,2\n", lon_column="lon", lat_column="lat")

    def test_csv_skips_bad_rows(self):
        from meridian.extract.adapters import extract_csv
        data = b"id,lon,lat,name\ng1,13.4,52.5,Berlin\ng2,,52.5,NoCoord\ng3,999,52.5,BadLon\ng4,11.5,48.1,Munich\n"
        recs, warns = extract_csv(data, lon_column="lon", lat_column="lat", id_column="id")
        self.assertEqual(len(recs), 2)
        self.assertEqual(len(warns), 2)

    def test_geojson_index_fallback_labelled(self):
        from meridian.extract.adapters import extract_geojson
        doc = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"name": "x"},
             "geometry": {"type": "Point", "coordinates": [0, 0]}}]}
        recs, warns = extract_geojson(json.dumps(doc).encode())
        self.assertEqual(recs[0].source_native_id, "__index_0")
        self.assertTrue(warns)


if __name__ == "__main__":
    unittest.main()
