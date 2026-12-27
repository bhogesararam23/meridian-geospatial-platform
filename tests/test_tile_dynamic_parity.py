#!/usr/bin/env python3
"""#117: dynamic MVT endpoint property parity with built archives.

Offline unit tests for meridian.tile.server._dynamic_tile_properties —
the dynamic endpoint must emit the same allowlisted properties
(public_id + first name-ish name + population) and the same stable
feature id as the archive build path (engine._tile_properties +
engine._stable_feature_id over the release-export property bag).
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile.engine import _stable_feature_id, _tile_properties  # noqa: E402
from meridian.tile.server import (  # noqa: E402
    _assertion_attr_bag, _dynamic_tile_properties)

EID = "018f3c2a-7b1e-7a3c-9d4e-2f6a8b0c1d2e"
PUB = f"mer:entity/{EID}"


def export_style_props(attr_rows):
    """Replicate release/engine._iter_features: entity props plus one
    attr:<predicate> key per assertion, last-wins per predicate,
    first-insertion position kept (assertion_id order)."""
    props = {"entity_id": EID, "entity_class": "place",
             "public_id": PUB, "licence_domains": ["public-domain"]}
    for row in attr_rows:
        pred, val = (row[1], row[2]) if len(row) == 3 else row
        props[f"attr:{pred}"] = val
    return props


def archive_tile_props(attr_rows):
    """What a built archive tile feature carries for this entity."""
    feat = {"properties": export_style_props(attr_rows)}
    return _tile_properties(feat, "place")


class DynamicPropertyParityTest(unittest.TestCase):
    def test_name_and_public_id_parity(self):
        rows = [(EID, "name", "Testville")]
        attrs = _assertion_attr_bag(rows)
        props, fid = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(props, archive_tile_props([("name", "Testville")]))
        self.assertEqual(props["name"], "Testville")
        self.assertEqual(props["public_id"], PUB)
        self.assertNotIn("entity_id", props)

    def test_population_emitted_like_archive(self):
        """#117 gap: archives emit `population`; dynamic previously did
        not query population assertions at all."""
        attr_rows = [(EID, "name", "Testville"),
                     (EID, "population", 12345)]
        attrs = _assertion_attr_bag(attr_rows)
        props, _ = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(props["population"], 12345)
        self.assertEqual(props, archive_tile_props(
            [("name", "Testville"), ("population", 12345)]))

    def test_feature_code_emitted_like_archive(self):
        attr_rows = [(EID, "name", "Amsterdam"),
                     (EID, "feature_code", "PPLC")]
        attrs = _assertion_attr_bag(attr_rows)
        props, _ = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(props["feature_code"], "PPLC")
        self.assertEqual(props, archive_tile_props(attr_rows))

    def test_population_rejects_malformed_like_archive(self):
        for bad in ("abc", -5, 1.5, True, {"v": 1}):
            props, _ = _dynamic_tile_properties(
                "place", PUB, EID, {"population": bad})
            self.assertNotIn("population", props, bad)

    def test_first_nameish_in_assertion_order_wins(self):
        """Archive picks the first attr:* name-ish key in export
        (assertion_id) order — not a fixed predicate priority."""
        # 'label' asserted before 'name': archive emits 'label' value.
        attr_rows = [(EID, "label", "Labelled"),
                     (EID, "name", "Named")]
        attrs = _assertion_attr_bag(attr_rows)
        props, _ = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(props["name"], "Labelled")
        self.assertEqual(props, archive_tile_props(
            [("label", "Labelled"), ("name", "Named")]))
        # reversed assertion order flips the winner, same as archive
        attr_rows = [(EID, "name", "Named"),
                     (EID, "label", "Labelled")]
        attrs = _assertion_attr_bag(attr_rows)
        props, _ = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(props["name"], "Named")

    def test_last_wins_per_predicate_keeps_first_position(self):
        attr_rows = [(EID, "name", "Old"), (EID, "population", 1),
                     (EID, "name", "New")]
        attrs = _assertion_attr_bag(attr_rows)
        props, _ = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(props["name"], "New")
        self.assertEqual(props["population"], 1)
        self.assertEqual(props, archive_tile_props(attr_rows))

    def test_non_allowlisted_assertions_never_leak(self):
        attrs = _assertion_attr_bag([
            (EID, "name", "Testville"),
            (EID, "wikidata", "Q123"),
            (EID, "official_name", "ShouldNotAppear")])
        props, _ = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(set(props), {"name", "public_id"})

    def test_stable_feature_id_matches_archive(self):
        attr_rows = [(EID, "name", "Testville"),
                     (EID, "population", 7)]
        attrs = _assertion_attr_bag(attr_rows)
        _, fid = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        archive_fid = _stable_feature_id(
            {"properties": export_style_props(attr_rows)})
        self.assertEqual(fid, archive_fid)

    def test_sorted_property_keys(self):
        """Archive canonicalizes MVT tag order via sorted keys."""
        attrs = _assertion_attr_bag([(EID, "population", 9),
                                     (EID, "name", "N")])
        props, _ = _dynamic_tile_properties(
            "place", PUB, EID, attrs[EID])
        self.assertEqual(list(props), sorted(props))

    def test_no_public_id_no_name(self):
        props, fid = _dynamic_tile_properties(
            "place", None, EID, {})
        self.assertEqual(props, {})
        self.assertIsInstance(fid, int)
        self.assertGreater(fid, 0)


if __name__ == "__main__":
    unittest.main()
