#!/usr/bin/env python3
"""GEO-0007 C: GeoNames dump adapter tests (offline, synthetic TSV).

Covers TSV parsing, zip member selection, filters, the optional
alternateNamesV2 merge, and malformed-row handling.
"""
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.extract.geonames import extract_geonames  # noqa: E402

# geonameid, name, asciiname, alternatenames, lat, lon, fclass, fcode,
# country, cc2, admin1..4, population, elevation, dem, timezone, moddate
_COLS = ("geonameid", "name", "asciiname", "alternatenames", "latitude",
         "longitude", "feature_class", "feature_code", "country_code",
         "cc2", "admin1", "admin2", "admin3", "admin4", "population",
         "elevation", "dem", "timezone", "modification_date")


def _row(gid, name, lat, lon, cc="FR", fc="P", fcode="PPLC", pop="500000",
         asciiname="", alts="", admin1=""):
    vals = {
        "geonameid": gid, "name": name, "asciiname": asciiname,
        "alternatenames": alts, "latitude": lat, "longitude": lon,
        "feature_class": fc, "feature_code": fcode, "country_code": cc,
        "cc2": "", "admin1": admin1, "admin2": "", "admin3": "",
        "admin4": "", "population": pop, "elevation": "",
        "dem": "", "timezone": "Europe/Paris",
        "modification_date": "2024-01-01",
    }
    return "\t".join(vals[c] for c in _COLS)


def _tsv(*rows: str) -> bytes:
    return ("\n".join(rows) + "\n").encode("utf-8")


def _zipped(member: str, payload: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(member, payload)
    return buf.getvalue()


FR_ROWS = [
    _row("2996944", "Paris", "48.8534951", "2.3483915",
         alts="Paris,Parigi", asciiname="Paris", admin1="11",
         pop="2102650"),
    _row("2988507", "Lyon", "45.7578136", "4.8323294",
         alts="Lugdunum", asciiname="Lyon", admin1="84", pop="520774"),
    _row("3041565", "Mont Blanc", "45.8329", "6.8652",
         fc="T", fcode="MT", pop="", admin1=""),
]

US_ROWS = [
    _row("5128581", "New York City", "40.7142691", "-74.0059729",
         cc="US", alts="NYC,New York", asciiname="New York City",
         admin1="NY", pop="8336817"),
]


class GeoNamesBasicTest(unittest.TestCase):
    def test_raw_tsv_parse(self):
        records, warnings = extract_geonames(_tsv(*FR_ROWS))
        self.assertEqual(len(records), 3)
        self.assertFalse([w for w in warnings if "skipped" in w])
        p = records[0]
        self.assertEqual(p.source_native_id, "2996944")
        self.assertEqual(p.geometry["payload"]["coordinates"],
                         [2.3483915, 48.8534951])  # lon,lat order!
        self.assertEqual(p.geometry["axis_order"], "lon_lat")
        self.assertEqual(p.geometry["source_crs"], "OGC:CRS84")
        self.assertEqual(p.attributes["name"], "Paris")
        self.assertEqual(p.attributes["ascii_name"], "Paris")
        self.assertEqual(p.attributes["alt_names"],
                         ["Paris", "Parigi"])
        self.assertEqual(p.attributes["population"], 2102650)
        self.assertEqual(p.attributes["admin1_code"], "11")

    def test_zip_member_selection(self):
        data = _zipped("FR.txt", _tsv(*FR_ROWS))
        records, _ = extract_geonames(data, member="FR.txt")
        self.assertEqual(len(records), 3)

    def test_zip_skips_readme_member(self):
        # real GeoNames zips ship readme.txt before the data file —
        # the adapter must never extract documentation as records
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("readme.txt", _tsv(*FR_ROWS))  # decoy, same shape
            zf.writestr("FR.txt", _tsv(*US_ROWS))
        records, _ = extract_geonames(buf.getvalue())
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].attributes["name"],
                         "New York City")

    def test_zip_picks_non_alt_member(self):
        # allCountries-style zip with a decoy alternateNames member
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("allCountries.txt", _tsv(*FR_ROWS))
            zf.writestr("alternateNamesV2.txt", b"junk")
        records, _ = extract_geonames(buf.getvalue())
        self.assertEqual(len(records), 3)
        self.assertTrue(all(r.source_native_id != "" for r in records))

    def test_country_filter(self):
        data = _tsv(*FR_ROWS, *US_ROWS)
        records, _ = extract_geonames(data, country_filter=["US"])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].attributes["name"],
                         "New York City")

    def test_feature_class_filter(self):
        records, _ = extract_geonames(_tsv(*FR_ROWS),
                                      feature_classes=["T"])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].attributes["feature_class"], "T")

    def test_min_population(self):
        # P500000 Paris kept, P520774 Lyon kept, T (peak, no pop) kept
        records, _ = extract_geonames(_tsv(*FR_ROWS),
                                      min_population=1000000)
        names = {r.attributes["name"] for r in records}
        self.assertIn("Paris", names)
        self.assertIn("Mont Blanc", names)   # non-P class unaffected
        self.assertNotIn("Lyon", names)      # 520k < 1M

    def test_max_records(self):
        records, warnings = extract_geonames(_tsv(*FR_ROWS),
                                             max_records=2)
        self.assertEqual(len(records), 2)
        self.assertTrue(any("max_records" in w for w in warnings))

    def test_bad_coordinates_skipped(self):
        bad = _row("1", "Nowhere", "999", "0")
        records, warnings = extract_geonames(_tsv(bad))
        self.assertEqual(records, [])
        self.assertTrue(any("bad coordinates" in w for w in warnings))

    def test_short_row_skipped(self):
        records, warnings = extract_geonames(_tsv("1\t2\t3"))
        self.assertEqual(records, [])
        self.assertTrue(any("cols < 19" in w for w in warnings))


class GeoNamesAltNamesTest(unittest.TestCase):
    """alternateNamesV2 merge — language-tagged variants."""

    ALT_COLS = ("alternateNameId", "geonameid", "isolanguage",
                "alternate_name", "isPreferredName", "isShortName",
                "isColloquialName", "isHistoricName", "from", "to")

    def _alt_tsv(self, rows):
        out = []
        for i, (gid, lang, name, pref, short, coll, hist) in \
                enumerate(rows, 1):
            vals = {"alternateNameId": str(i), "geonameid": gid,
                    "isolanguage": lang, "alternate_name": name,
                    "isPreferredName": pref, "isShortName": short,
                    "isColloquialName": coll, "isHistoricName": hist,
                    "from": "", "to": ""}
            out.append("\t".join(str(vals[c]) for c in self.ALT_COLS))
        return ("\n".join(out) + "\n").encode()

    def test_alt_names_v2_merge(self):
        alt = self._alt_tsv([
            ("2996944", "fr", "Paris", "1", "0", "0", "0"),
            ("2996944", "de", "Paris", "1", "0", "0", "0"),
            ("2996944", "post", "75000", "0", "0", "0", "0"),
            ("9999999", "en", "Unrelated", "0", "0", "0", "0"),
        ])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "alternateNamesV2.txt"
            p.write_bytes(alt)
            records, warnings = extract_geonames(
                _tsv(*FR_ROWS), alt_names_path=str(p))
        paris = next(r for r in records
                     if r.source_native_id == "2996944")
        v2 = paris.attributes["alt_names_v2"]
        names = {(e["name"], e.get("lang")) for e in v2}
        self.assertIn(("Paris", "fr"), names)
        self.assertIn(("Paris", "de"), names)
        # 'post' is a non-language code — name kept, lang dropped
        self.assertIn(("75000", None), names)
        # unrelated geonameid never attached
        self.assertFalse(any(e["name"] == "Unrelated" for e in v2))
        self.assertTrue(any("alternateNamesV2" in w for w in warnings))

    def test_alt_names_v2_zip(self):
        alt = self._alt_tsv([("2988507", "en", "Lyon", "0", "1",
                              "0", "0")])
        with tempfile.TemporaryDirectory() as td:
            zp = Path(td) / "alternateNamesV2.zip"
            zp.write_bytes(_zipped("alternateNamesV2.txt", alt))
            records, _ = extract_geonames(_tsv(*FR_ROWS),
                                          alt_names_path=str(zp))
        lyon = next(r for r in records
                    if r.source_native_id == "2988507")
        e = lyon.attributes["alt_names_v2"][0]
        self.assertEqual(e["name"], "Lyon")
        self.assertTrue(e["short"])

    def test_missing_alt_file_warns_not_fails(self):
        records, warnings = extract_geonames(
            _tsv(*FR_ROWS), alt_names_path="/nonexistent/x.zip")
        self.assertEqual(len(records), 3)
        self.assertTrue(any("not found" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
