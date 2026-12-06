"""GeoJSON release export streams and stays byte-compatible. No database."""
import json
import tempfile
import unittest
from pathlib import Path

from meridian.release.engine import _canonical_json, write_feature_collection


class StreamGeoJSONTests(unittest.TestCase):
    def test_stream_matches_canonical_document(self):
        feats = [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [1, 2]},
             "properties": {"entity_id": "b", "name": "B"}},
            {"type": "Feature", "geometry": None,
             "properties": {"entity_id": "a", "z": 1, "m": 2}},
        ]
        expected = _canonical_json(
            {"type": "FeatureCollection", "features": feats})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.geojson"
            n = write_feature_collection(path, feats)
            self.assertEqual(n, 2)
            self.assertEqual(path.read_bytes(), expected)
            # the writer must not have required the caller to json.dumps the collection
            self.assertIn(b'"type":"FeatureCollection"', path.read_bytes())


if __name__ == "__main__":
    unittest.main()
