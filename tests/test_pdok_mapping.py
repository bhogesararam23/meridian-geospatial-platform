"""PDOK BRK mapping + search feature-type contracts (GEO-0015)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.extract.mapping import apply_mapping, load_mapping  # noqa: E402
from meridian.search.documents import _feature_type  # noqa: E402


def _load(name: str) -> dict:
    return load_mapping(json.loads(
        (ROOT / "mappings" / name).read_text(encoding="utf-8")))


class PdokMappingTest(unittest.TestCase):
    def _record(self, props: dict) -> dict:
        return {
            "source_record_id": "11111111-1111-1111-1111-111111111111",
            "dataset_id": "pdok-bestuurlijke-gebieden",
            "source_native_id": props["identificatie"],
            "attributes": props,
            "licence_domain": "open",
            "geometry": {
                "payload": {"type": "Polygon",
                            "coordinates": [[[5.0, 52.0], [5.1, 52.0],
                                             [5.1, 52.1], [5.0, 52.1],
                                             [5.0, 52.0]]]},
                "payload_format": "geojson",
                "source_crs": "OGC:CRS84",
                "axis_order": "lon_lat",
            },
        }

    def test_province_maps_dutch_name_and_country(self):
        mapped = apply_mapping(self._record({
            "code": "24", "identificatie": "PV24",
            "ligt_in_land_naam": "Nederland", "naam": "Flevoland",
        }), _load("pdok-brk-provincie.mapping.json"))
        self.assertEqual(mapped["entity_class"], "first_order_admin")
        self.assertEqual(mapped["attributes"]["name"], "Flevoland")
        self.assertEqual(mapped["attributes"]["country_code"], "NL")
        self.assertEqual(mapped["attributes"]["admin1_name"], "Flevoland")
        self.assertEqual(mapped["external_ids"][0]["external_id"], "PV24")

    def test_municipality_keeps_province_parent_fields(self):
        mapped = apply_mapping(self._record({
            "code": "0263", "identificatie": "GM0263",
            "ligt_in_provincie_code": "25",
            "ligt_in_provincie_naam": "Gelderland",
            "naam": "Maasdriel",
        }), _load("pdok-brk-gemeente.mapping.json"))
        self.assertEqual(mapped["entity_class"], "boundary")
        self.assertEqual(mapped["attributes"]["admin1_name"], "Gelderland")
        self.assertEqual(mapped["attributes"]["admin2_name"], "Maasdriel")
        self.assertEqual(mapped["attributes"]["country_code"], "NL")

    def test_land_maps_as_country(self):
        mapped = apply_mapping(self._record({
            "code": "6030", "identificatie": "LND6030", "naam": "Nederland",
        }), _load("pdok-brk-land.mapping.json"))
        self.assertEqual(mapped["entity_class"], "country")
        self.assertEqual(mapped["attributes"]["name"], "Nederland")

    def test_admin_classes_are_search_regions(self):
        self.assertEqual(_feature_type("first_order_admin", {}), "region")
        self.assertEqual(_feature_type("boundary", {}), "region")
        self.assertEqual(_feature_type("country", {}), "country")

    def test_bgt_pand_draft_mapping_uses_live_sample_fields(self):
        mapped = apply_mapping({
            "source_record_id": "11111111-1111-1111-1111-111111111111",
            "dataset_id": "pdok-bgt",
            "source_native_id": "G0858.0000b367299f47c9b4b5235d3dd44937",
            "attributes": {
                "lokaal_id": "G0858.0000b367299f47c9b4b5235d3dd44937",
                "bag_pnd": "0858100000004395",
                "status": "bestaand",
                "bronhouder": "G0858",
                "relatieve_hoogteligging": 0,
            },
            "licence_domain": "open",
            "geometry": {
                "payload": {"type": "MultiPolygon",
                            "coordinates": [[[[5.42, 51.30], [5.43, 51.30],
                                              [5.43, 51.31], [5.42, 51.30]]]]},
                "payload_format": "geojson",
                "source_crs": "OGC:CRS84",
                "axis_order": "lon_lat",
            },
        }, _load("pdok-bgt-pand.mapping.json"))
        self.assertEqual(mapped["entity_class"], "building")
        self.assertEqual(mapped["attributes"]["source_local_id"],
                         "G0858.0000b367299f47c9b4b5235d3dd44937")
        self.assertEqual(mapped["attributes"]["bag_pand_id"], "0858100000004395")
        self.assertEqual(mapped["attributes"]["country_code"], "NL")
        self.assertEqual(mapped["external_ids"][0]["namespace"], "bgt")
