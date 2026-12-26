#!/usr/bin/env python3
"""GEO-0005 M3 adapter + schema-mapping tests (offline, no DB).

Builds real GeoPackage / GeoParquet / Shapefile fixtures in memory and
exercises the adapters plus the versioned mapping layer.
"""
import io
import json
import sqlite3
import struct
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.extract import gpkg, geoparquet, shapefile  # noqa: E402
from meridian.extract.mapping import (apply_mapping, load_mapping,  # noqa: E402
                                       proposals_for_record)

from shapely.geometry import Point  # noqa: E402
from shapely import wkb as shapely_wkb  # noqa: E402


def _wkb_point(lon, lat):
    return shapely_wkb.dumps(Point(lon, lat))


def _gpkg_blob(wkb: bytes, srs_id: int = 4326, flags: int = 0) -> bytes:
    """Minimal GeoPackageBinary: GP + version + flags + srs_id + WKB."""
    return b"GP" + bytes([0, flags]) + struct.pack("<I", srs_id) + wkb


def build_gpkg(layers=("places",)) -> bytes:
    """Minimal valid GeoPackage with one point layer per name."""
    io.BytesIO()
    # sqlite needs a real file path; use tempfile via tempfile module
    import tempfile
    import os
    fd, path = tempfile.mkstemp(suffix=".gpkg")
    os.close(fd)
    try:
        conn = sqlite3.connect(path)
        conn.executescript("""
        CREATE TABLE gpkg_spatial_ref_sys (
            srs_name TEXT NOT NULL, srs_id INTEGER NOT NULL PRIMARY KEY,
            organization TEXT NOT NULL, organization_coordsys_id INTEGER NOT NULL,
            definition TEXT NOT NULL, description TEXT);
        CREATE TABLE gpkg_contents (
            table_name TEXT NOT NULL PRIMARY KEY, data_type TEXT NOT NULL,
            identifier TEXT UNIQUE, description TEXT DEFAULT '',
            last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE,
            srs_id INTEGER);
        CREATE TABLE gpkg_geometry_columns (
            table_name TEXT NOT NULL, column_name TEXT NOT NULL,
            geometry_type_name TEXT NOT NULL, srs_id INTEGER NOT NULL,
            z TINYINT, m TINYINT,
            CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name));
        """)
        conn.execute(
            "INSERT INTO gpkg_spatial_ref_sys VALUES "
            "('WGS 84',4326,'EPSG',4326,'GEOGCS[...]',NULL)")
        conn.execute(
            "INSERT INTO gpkg_contents (table_name,data_type,identifier,srs_id)"
            " VALUES ('places','features','Places',4326)")
        conn.execute(
            "INSERT INTO gpkg_geometry_columns VALUES "
            "('places','geom','POINT',4326,0,0)")
        conn.execute(
            'CREATE TABLE places (fid INTEGER PRIMARY KEY AUTOINCREMENT,'
            ' name TEXT, geom BLOB)')
        conn.execute("INSERT INTO places (name, geom) VALUES (?,?)",
                     ("Alpha", _gpkg_blob(_wkb_point(10.0, 20.0))))
        conn.execute("INSERT INTO places (name, geom) VALUES (?,?)",
                     ("Beta", _gpkg_blob(_wkb_point(-5.0, 51.0))))
        conn.execute("INSERT INTO places (name, geom) VALUES (?,?)",
                     ("Gamma", None))  # NULL geometry row
        conn.commit()
        conn.close()
        with open(path, "rb") as f:
            data = f.read()
        for _ in range(5):
            try:
                os.unlink(path)
                break
            except PermissionError:
                import time
                time.sleep(0.05)
        return data
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_geoparquet() -> bytes:
    import pyarrow as pa
    import pyarrow.parquet as pq

    wkb1 = _wkb_point(1.0, 2.0)
    wkb2 = _wkb_point(3.0, 4.0)
    table = pa.table({
        "id": pa.array(["p1", "p2"], type=pa.string()),
        "name": pa.array(["One", "Two"], type=pa.string()),
        "geometry": pa.array([wkb1, wkb2], type=pa.binary()),
    })
    geo_meta = {
        "version": "1.0.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "geometry_types": ["Point"],
                "crs": {"id": {"authority": "OGC", "code": "CRS84"}},
            }
        },
    }
    schema = table.schema.with_metadata({b"geo": json.dumps(geo_meta).encode()})
    table = table.cast(schema)
    buf = io.BytesIO()
    pq.write_table(table, buf)
    return buf.getvalue()


def build_shapefile_zip() -> bytes:
    """Real shapefile set (shp/shx/dbf/prj) zipped in memory."""
    import shapefile as shp_mod
    import tempfile
    import os

    tmp = tempfile.mkdtemp()
    base = os.path.join(tmp, "test")
    try:
        w = shp_mod.Writer(base, shapeType=shp_mod.POINT)
        w.field("NAME", "C", 20)
        w.field("POP", "N", 10)
        for name, pop, xy in (("North", 100, (5.0, 6.0)),
                              ("South", 200, (-30.0, -40.0))):
            s = shp_mod.Shape(shapeType=shp_mod.POINT)
            s.points = [xy]
            w.record(name, pop)
            w.shape(s)
        w.close()

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for ext in ("shp", "shx", "dbf"):
                with open(f"{base}.{ext}", "rb") as f:
                    z.writestr(f"test.{ext}", f.read())
            z.writestr("test.prj",
                       'GEOGCS["WGS 84",DATUM["WGS_1984",'
                       'SPHEROID["WGS 84",6378137,298.257223563]],'
                       'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]')
        return buf.getvalue()
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


class GpkgAdapterTest(unittest.TestCase):
    def setUp(self):
        self.data = build_gpkg()

    def test_extracts_all_layers_with_native_ids(self):
        recs, warns = gpkg.extract_gpkg(self.data)
        self.assertEqual(len(recs), 3)
        self.assertEqual([r.source_native_id for r in recs],
                         ["places:1", "places:2", "places:3"])
        names = [r.attributes.get("name") for r in recs]
        self.assertEqual(names, ["Alpha", "Beta", "Gamma"])

    def test_geometry_decoded_geojson(self):
        recs, _ = gpkg.extract_gpkg(self.data)
        r = recs[0]
        self.assertEqual(r.geometry["payload_format"], "geojson")
        self.assertEqual(r.geometry["payload"]["type"], "Point")
        self.assertAlmostEqual(r.geometry["payload"]["coordinates"][0], 10.0)
        self.assertEqual(r.geometry["source_crs"], "OGC:CRS84")

    def test_null_geometry_warns_but_keeps_record(self):
        recs, warns = gpkg.extract_gpkg(self.data)
        self.assertIsNone(recs[2].geometry)
        self.assertTrue(any("NULL geometry" in w for w in warns))

    def test_layer_selection(self):
        recs, _ = gpkg.extract_gpkg(self.data, layers=["places"])
        self.assertEqual(len(recs), 3)
        with self.assertRaises(ValueError):
            gpkg.extract_gpkg(self.data, layers=["nonexistent"])

    def test_id_column_override(self):
        recs, _ = gpkg.extract_gpkg(self.data, id_column="name")
        self.assertEqual(recs[0].source_native_id, "Alpha")

    def test_layer_tagged_in_attributes(self):
        recs, _ = gpkg.extract_gpkg(self.data)
        self.assertTrue(all(r.attributes.get("__layer__") == "places"
                            for r in recs))

    def test_non_gpkg_rejected(self):
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE t (a INTEGER)")
            conn.commit()
            conn.close()
            with open(path, "rb") as f:
                data = f.read()
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        with self.assertRaises(ValueError):
            gpkg.extract_gpkg(data)


class GeoParquetAdapterTest(unittest.TestCase):
    def setUp(self):
        self.data = build_geoparquet()

    def test_extracts_features_with_crs(self):
        recs, warns = geoparquet.extract_geoparquet(self.data,
                                                    id_column="id")
        self.assertEqual(len(recs), 2)
        self.assertEqual([r.source_native_id for r in recs], ["p1", "p2"])
        self.assertEqual(recs[0].attributes["name"], "One")
        self.assertEqual(recs[0].geometry["payload_format"], "geojson")
        self.assertEqual(recs[0].geometry["source_crs"], "OGC:CRS84")

    def test_row_fallback_id_when_no_id_column(self):
        recs, warns = geoparquet.extract_geoparquet(self.data)
        self.assertEqual(recs[0].source_native_id, "__row_0")
        self.assertTrue(any("positional fallback" in w for w in warns))

    def test_missing_geo_metadata_rejected(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        buf = io.BytesIO()
        pq.write_table(pa.table({"a": [1]}), buf)
        with self.assertRaises(ValueError):
            geoparquet.extract_geoparquet(buf.getvalue())


class ShapefileAdapterTest(unittest.TestCase):
    def setUp(self):
        self.data = build_shapefile_zip()

    def test_zip_set_extracts_attributes_and_geometry(self):
        recs, warns = shapefile.extract_shapefile(self.data,
                                                  id_column="NAME")
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0].source_native_id, "North")
        self.assertEqual(recs[0].attributes["POP"], 100)
        self.assertEqual(recs[0].geometry["payload_format"], "geojson")
        coords = recs[0].geometry["payload"]["coordinates"]
        self.assertAlmostEqual(coords[0], 5.0)
        self.assertAlmostEqual(coords[1], 6.0)

    def test_prj_wgs84_recognized_as_epsg4326(self):
        recs, _ = shapefile.extract_shapefile(self.data)
        self.assertEqual(recs[0].geometry["source_crs"], "EPSG:4326")
        self.assertEqual(recs[0].geometry["axis_order"], "lon_lat")

    def test_unknown_prj_passed_through_unlabeled_axis(self):
        import io
        import zipfile
        buf = io.BytesIO()
        # reuse fixture but swap prj for an unrecognized projected CRS
        with zipfile.ZipFile(io.BytesIO(self.data), "r") as zin, \
                zipfile.ZipFile(buf, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename.endswith(".prj"):
                    data = (b'PROJCS["Unknown_Grid",GEOGCS["GCS_Custom",'
                            b'DATUM["D",SPHEROID["S",6378137,298.257]]]]')
                zout.writestr(item, data)
        recs, _ = shapefile.extract_shapefile(buf.getvalue())
        self.assertIn("Unknown_Grid", recs[0].geometry["source_crs"])
        self.assertEqual(recs[0].geometry["axis_order"], "unknown")

    def test_cp1252_dbf_falls_back_instead_of_crashing(self):
        """Review 2: real-world DBFs are cp1252, not utf-8. A high-byte
        char must degrade to replacement chars + warning, not kill the
        whole extraction."""
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.data), "r") as zin, \
                zipfile.ZipFile(buf, "w") as zout:
            for item in zin.infolist():
                b = zin.read(item.filename)
                if item.filename.endswith(".dbf"):
                    # 0xE8 is 'è' in cp1252, invalid as standalone utf-8
                    b = b.replace(b"North", b"Nor\xe8h", 1)
                zout.writestr(item, b)
        recs, warns = shapefile.extract_shapefile(buf.getvalue())
        self.assertTrue(recs)
        self.assertTrue(any("cp1252" in w for w in warns))

    def test_path_traversal_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("../evil.shp", b"x")
        with self.assertRaises(ValueError):
            shapefile.extract_shapefile(buf.getvalue())

    def test_no_shp_member_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("readme.txt", b"hi")
        with self.assertRaises(ValueError):
            shapefile.extract_shapefile(buf.getvalue())

    def test_zip_member_count_cap(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for i in range(shapefile.MAX_ZIP_MEMBERS + 1):
                z.writestr(f"f{i}.txt", b"x")
        with self.assertRaises(ValueError):
            shapefile.extract_shapefile(buf.getvalue())


class MappingTest(unittest.TestCase):
    def _record(self):
        return {
            "source_record_id": "11111111-1111-1111-1111-111111111111",
            "dataset_id": "ds", "source_native_id": "n1",
            "attributes": {"name": "Foo", "pop": "1234", "junk": "x"},
            "licence_domain": "open",
            "geometry": {"payload": {"type": "Point",
                                     "coordinates": [1.0, 2.0]},
                         "payload_format": "geojson",
                         "source_crs": "EPSG:4326", "axis_order": "lon_lat"},
        }

    def _mapping(self):
        return {
            "mapping_version": "1.0", "entity_class": "city",
            "attributes": {
                "name": "name",
                "population": {"field": "pop", "type": "integer"},
            },
            "drop_fields": ["junk"],
            "external_ids": [{"namespace": "src", "field": "name"}],
        }

    def test_mapping_validation(self):
        with self.assertRaises(ValueError):
            load_mapping({"mapping_version": "9.9", "entity_class": "x"})
        with self.assertRaises(ValueError):
            load_mapping({"mapping_version": "1.0"})
        with self.assertRaises(ValueError):
            load_mapping({"mapping_version": "1.0", "entity_class": "x",
                          "attributes": {"a": {"field": "f",
                                               "type": "bogus"}}})

    def test_apply_mapping_types_and_drops(self):
        m = load_mapping(self._mapping())
        out = apply_mapping(self._record(), m)
        self.assertEqual(out["attributes"],
                         {"name": "Foo", "population": 1234})
        self.assertNotIn("junk", out["attributes"])
        self.assertEqual(len(out["external_ids"]), 1)
        self.assertEqual(out["external_ids"][0]["namespace"], "src")

    def test_apply_mapping_type_failure_warns_and_rejects(self):
        rec = self._record()
        rec["attributes"]["pop"] = "not-a-number"
        m = load_mapping(self._mapping())
        out = apply_mapping(rec, m)
        self.assertNotIn("population", out["attributes"])
        self.assertTrue(out["warnings"])
        self.assertIn("population", out["rejected"])

    def test_geometry_required_enforced(self):
        m = load_mapping({**self._mapping(),
                          "geometry": {"required": True}})
        rec = self._record()
        rec["geometry"] = None
        with self.assertRaises(ValueError):
            apply_mapping(rec, m)

    def test_proposals_single_entity_create_with_geometry(self):
        m = load_mapping(self._mapping())
        rec = self._record()
        mapped = apply_mapping(rec, m)
        specs = proposals_for_record(rec, mapped, m)
        self.assertEqual(len(specs), 1)
        s = specs[0]
        self.assertEqual(s["proposal_type"], "entity_create")
        self.assertEqual(s["payload"]["entity_class"], "city")
        self.assertEqual(s["payload"]["source_record_id"],
                         rec["source_record_id"])
        self.assertIsNotNone(s["payload"]["geometry"])
        self.assertEqual(s["payload"]["external_ids"][0]["external_id"],
                         "Foo")
        self.assertTrue(s["idempotency_key"].startswith("map-ent-"))
        self.assertEqual(s["agent_version"], "mapping/1.0")

    def test_idempotency_key_deterministic(self):
        m = load_mapping(self._mapping())
        rec = self._record()
        mapped = apply_mapping(rec, m)
        k1 = proposals_for_record(rec, mapped, m)[0]["idempotency_key"]
        k2 = proposals_for_record(rec, mapped, m)[0]["idempotency_key"]
        self.assertEqual(k1, k2)

    def test_constants_fill_missing_attributes_only(self):
        spec = {**self._mapping(),
                "constants": {"country_code": "NL", "name": "Invented"}}
        m = load_mapping(spec)
        out = apply_mapping(self._record(), m)
        self.assertEqual(out["attributes"]["country_code"], "NL")
        self.assertEqual(out["attributes"]["name"], "Foo")

    def test_constants_must_be_object(self):
        with self.assertRaises(ValueError):
            load_mapping({**self._mapping(), "constants": ["NL"]})


if __name__ == "__main__":
    unittest.main()
