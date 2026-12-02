"""Contract tests: canonical JSON Schemas validate correctly (offline)."""
import unittest
from pathlib import Path

from meridian.canonical import schema_check

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "meridian" / "canonical" / "schema"


def _minimal(schema_name: str) -> dict:
    """Build a minimally-valid object per schema by filling required fields."""
    import json
    schema = json.loads((SCHEMA_DIR / schema_name).read_text())
    obj = {"schema_version": "1.0"}
    for req in schema.get("required", []):
        if req == "schema_version":
            continue
        prop = schema["properties"].get(req, {})
        t = prop.get("type")
        if t == "string" or (isinstance(t, list) and "string" in t):
            if "enum" in prop:
                obj[req] = prop["enum"][0]
            elif prop.get("format") == "uuid":
                obj[req] = "123e4567-e89b-72d3-a456-426614174000"
            elif prop.get("pattern", "").startswith("^mer:entity"):
                obj[req] = "mer:entity/123e4567-e89b-72d3-a456-426614174000"
            elif prop.get("pattern") == "^[0-9a-f]{64}$":
                obj[req] = "a" * 64
            elif prop.get("minLength"):
                obj[req] = "x" * prop["minLength"]
            elif req in ("subject_id", "object_id", "entity_id", "proposal_id",
                         "assertion_id", "source_record_id", "release_id",
                         "asset_id", "dataset_id", "source_id", "mapping_id",
                         "representation_id", "geometry_version_id",
                         "observation_id", "assessment_id", "run_id",
                         "change_event_id", "verdict_id", "decision_id",
                         "transaction_id", "provider_id"):
                obj[req] = "test-id"
            else:
                obj[req] = "v"
        elif t == "object" or (isinstance(t, list) and "object" in t):
            obj[req] = {}
        elif t == "array" or (isinstance(t, list) and "array" in t):
            obj[req] = []
        elif t == "integer" or (isinstance(t, list) and "integer" in t):
            obj[req] = 0
        elif t == "number" or (isinstance(t, list) and "number" in t):
            obj[req] = 0.5
        elif "boolean" in (t if isinstance(t, list) else [t]):
            obj[req] = True
        else:
            obj[req] = None
    return obj


class TestSchemasLoad(unittest.TestCase):
    def test_all_schemas_load_and_have_version_contract(self):
        names = schema_check.schema_names()
        self.assertGreaterEqual(len(names), 18)
        for name in names:
            with self.subTest(schema=name):
                schema = schema_check._load(name)
                self.assertEqual(schema["$schema"],
                                 "https://json-schema.org/draft/2020-12/schema")
                self.assertIn("schema_version", schema["required"])

    def test_minimal_objects_validate(self):
        for name in schema_check.schema_names():
            obj = _minimal(name)
            errors = schema_check.validate(obj, name)
            with self.subTest(schema=name):
                self.assertEqual(errors, [], f"{name}: {errors}")

    def test_rejects_bad_version_and_extra_required(self):
        bad = _minimal("entity.schema.json")
        bad["schema_version"] = "2.0"
        self.assertTrue(schema_check.validate(bad, "entity.schema.json"))
        del bad["entity_class"]
        bad["schema_version"] = "1.0"
        self.assertTrue(schema_check.validate(bad, "entity.schema.json"))

    def test_entity_lifecycle_enum(self):
        bad = _minimal("entity.schema.json")
        bad["lifecycle_status"] = "deleted"  # not a valid state
        self.assertTrue(schema_check.validate(bad, "entity.schema.json"))

    def test_proposal_status_enum(self):
        bad = _minimal("proposal.schema.json")
        bad["status"] = "half-done"
        self.assertTrue(schema_check.validate(bad, "proposal.schema.json"))

    def test_assertion_confidence_bounds(self):
        bad = _minimal("assertion.schema.json")
        bad["confidence"] = 1.5
        self.assertTrue(schema_check.validate(bad, "assertion.schema.json"))


if __name__ == "__main__":
    unittest.main()
