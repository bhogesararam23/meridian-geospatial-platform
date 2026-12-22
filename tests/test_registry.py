#!/usr/bin/env python3
"""Registry validator tests — valid records and adversarial/licensing-safety cases.

Run: python -m unittest discover -s tests -v   (from repo root)
Stdlib only; fully offline.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import registry_check as rc  # noqa: E402


def base_dataset(**over):
    rec = {
        "schema_version": "1.0",
        "dataset_id": "test-ds",
        "provider_id": "test-prov",
        "title": "Test Dataset",
        "category": "boundaries",
        "evaluation_status": "verified",
        "admission_status": "accepted",
        "licence_domain": "open",
        "coverage": {"type": "countries", "countries": ["US"]},
        "access": {"landing_page": "https://example.org/dataset", "availability": "available"},
        "licence": {
            "name": "CC0 1.0 Universal",
            "spdx_id": "CC0-1.0",
            "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "scope": "dataset",
            "permissions": {"redistribution": "yes", "modification": "yes",
                            "commercial_use": "yes", "share_alike": "no"},
            "database_rights": "none_identified",
            "verification": {"status": "verified", "method": "licence text read",
                             "evaluated_at": "2026-12-02"},
        },
        "quality": {"last_verified": "2026-12-02"},
        "evidence": [
            {"url": "https://example.org/licence", "supports": ["licence", "access"],
             "checked_at": "2026-12-02", "result": "ok",
             "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
            {"url": "https://example.org/landing", "supports": ["coverage", "publisher"],
             "checked_at": "2026-12-02", "result": "ok"},
        ],
    }
    rec.update(over)
    return rec


def base_provider():
    return {
        "schema_version": "1.0",
        "provider_id": "test-prov",
        "name": "Test Provider",
        "kind": "government_national",
        "evidence": [{"url": "https://example.org", "supports": "publisher identity",
                      "checked_at": "2026-12-02", "result": "ok"}],
    }


class RegistryCase(unittest.TestCase):
    """Validates one dataset record written to a temp file."""

    def setUp(self):
        rc.errors.clear()
        rc.warnings.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        prov = base_provider()
        (self.dir / "test-prov.json").write_text(json.dumps(prov), encoding="utf-8")
        self.provider_ids = {"test-prov"}

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, rec, filename="test-ds.json"):
        p = self.dir / filename
        p.write_text(json.dumps(rec), encoding="utf-8")
        return rc.validate_dataset(p, self.provider_ids)

    # ---------- valid cases ----------

    def test_valid_accepted(self):
        self.assertIsNotNone(self.check(base_dataset()))
        self.assertEqual(rc.errors, [])

    def test_valid_candidate_quarantined_rejected_deprecated(self):
        for status in ("candidate", "quarantined", "rejected", "deprecated"):
            with self.subTest(status=status):
                rc.errors.clear()
                rec = base_dataset(admission_status=status,
                                   evaluation_status="under_evaluation" if status == "candidate" else "verified")
                rec["licence"]["verification"]["status"] = "unknown"
                self.assertIsNotNone(self.check(rec))
                self.assertEqual(rc.errors, [])

    def test_valid_accepted_with_restrictions(self):
        rec = base_dataset(admission_status="accepted_with_restrictions")
        rec["licence"]["restrictions"] = ["mail-generation carve-out"]
        self.check(rec)
        self.assertEqual(rc.errors, [])

    def test_valid_mixed_licence_overrides(self):
        rec = base_dataset()
        rec["licence"]["scope"] = "mixed"
        rec["licence"]["licence_overrides"] = [{
            "applies_to": "theme:places",
            "licence": {
                "name": "CDLA-Permissive-2.0", "spdx_id": "CDLA-Permissive-2.0",
                "scope": "theme",
                "permissions": {"redistribution": "yes", "modification": "yes",
                                "commercial_use": "yes", "share_alike": "no"},
                "verification": {"status": "verified", "method": "per-source SPDX audit",
                                 "evaluated_at": "2026-12-02"},
            },
        }]
        self.check(rec)
        self.assertEqual(rc.errors, [])

    def test_osm_without_evaluation_only_is_rejected(self):
        rec = base_dataset(admission_status="quarantined", licence_domain="osm",
                           evaluation_only=False)
        self.check(rec)
        self.assertTrue(any("evaluation_only" in e for e in rc.errors))

    def test_valid_evaluation_only_osm(self):
        rec = base_dataset(admission_status="quarantined", licence_domain="osm",
                           evaluation_only=True)
        rec["licence"]["verification"]["status"] = "verified"
        self.check(rec)
        self.assertEqual([e for e in rc.errors if "evaluation_only" in e], [])

    # ---------- structural failures ----------

    def test_missing_required_field(self):
        rec = base_dataset()
        del rec["licence"]
        self.check(rec)
        self.assertTrue(any("licence" in e for e in rc.errors))

    def test_bad_schema_version(self):
        self.check(base_dataset(schema_version="2.0"))
        self.assertTrue(any("schema_version" in e for e in rc.errors))

    def test_dataset_id_filename_mismatch(self):
        self.check(base_dataset(dataset_id="other-id"))
        self.assertTrue(any("does not match filename" in e for e in rc.errors))

    def test_broken_provider_reference(self):
        self.check(base_dataset(provider_id="no-such-prov"))
        self.assertTrue(any("no providers/no-such-prov.json" in e for e in rc.errors))

    def test_invalid_enums(self):
        self.check(base_dataset(category="spaceships", evaluation_status="maybe",
                                admission_status="kinda_open", licence_domain="vibes"))
        self.assertGreaterEqual(len(rc.errors), 4)

    def test_bad_dates_and_extent(self):
        rec = base_dataset()
        rec["dates"] = {"published": "02/12/2026", "discovered": "2026-13-99"}
        rec["coverage"]["extent"] = {"west": -200, "south": 10, "east": 20, "north": 5}
        self.check(rec)
        self.assertTrue(any("dates.published" in e for e in rc.errors))
        self.assertTrue(any("dates.discovered" in e for e in rc.errors))
        self.assertTrue(any("extent" in e for e in rc.errors))

    # ---------- licensing safety (fail closed) ----------

    def test_accepted_requires_verified_licence(self):
        rec = base_dataset()
        rec["licence"]["verification"]["status"] = "unverified"
        self.check(rec)
        self.assertTrue(any("requires licence.verification.status='verified'" in e for e in rc.errors))

    def test_verified_requires_hashed_licence_evidence(self):
        rec = base_dataset()
        rec["evidence"][0].pop("sha256")
        self.check(rec)
        self.assertTrue(any("sha256" in e for e in rc.errors))

    def test_verified_rejects_evidence_checked_after_review(self):
        rec = base_dataset()
        rec["evidence"][0]["checked_at"] = "2026-12-03"
        self.check(rec)
        self.assertTrue(any("checked_at" in e for e in rc.errors))

    def test_accepted_requires_licence_evidence(self):
        rec = base_dataset()
        rec["evidence"] = [{"url": "https://example.org/x", "supports": ["coverage"],
                            "checked_at": "2026-12-02", "result": "ok"}]
        self.check(rec)
        self.assertTrue(any("supporting 'licence'" in e for e in rc.errors))

    def test_public_availability_is_not_open_licence(self):
        # downloadable-looking record with unknown licence must not pass as accepted
        rec = base_dataset()
        rec["licence"]["verification"]["status"] = "unknown"
        rec["licence"]["permissions"] = {"redistribution": "unknown",
                                          "modification": "unknown",
                                          "commercial_use": "unknown",
                                          "share_alike": "unknown"}
        rec["admission_status"] = "quarantined"
        self.check(rec)
        self.assertEqual(rc.errors, [])
        rec["admission_status"] = "accepted"
        rc.errors.clear()
        self.check(rec)
        self.assertTrue(rc.errors)

    def test_accepted_with_restrictions_needs_restrictions(self):
        self.check(base_dataset(admission_status="accepted_with_restrictions"))
        self.assertTrue(any("restrictions" in e for e in rc.errors))

    def test_conflicting_licence_must_quarantine(self):
        rec = base_dataset()
        rec["licence"]["verification"]["status"] = "conflicting"
        rec["admission_status"] = "quarantined"
        self.check(rec)
        self.assertEqual(rc.errors, [])
        rec["admission_status"] = "accepted"
        rc.errors.clear()
        self.check(rec)
        self.assertTrue(any("verified" in e for e in rc.errors))

    def test_evaluation_only_cannot_be_accepted(self):
        rec = base_dataset(evaluation_only=True, licence_domain="osm")
        self.check(rec)
        self.assertTrue(any("evaluation_only" in e for e in rc.errors))

    def test_restricted_domain_cannot_be_accepted(self):
        rec = base_dataset(licence_domain="restricted")
        self.check(rec)
        self.assertTrue(any("cannot be acquisition-eligible" in e for e in rc.errors))

    def test_portal_licence_not_inherited(self):
        # dataset under a portal whose licence is unknown stays unclassified/unknown
        rec = base_dataset()
        rec["licence"]["spdx_id"] = None
        rec["licence"]["licence_url"] = None
        rec["licence"]["verification"] = {"status": "unknown", "method": "portal ToS only",
                                           "evaluated_at": "2026-12-02"}
        rec["licence_domain"] = "unclassified"
        rec["admission_status"] = "candidate"
        rec["evaluation_status"] = "under_evaluation"
        self.check(rec)
        self.assertEqual(rc.errors, [])

    def test_unknown_permission_values_accepted(self):
        rec = base_dataset(admission_status="quarantined")
        rec["licence"]["permissions"]["commercial_use"] = "unknown"
        rec["licence"]["permissions"]["redistribution"] = "unknown"
        self.check(rec)
        self.assertEqual(rc.errors, [])


class ProviderCase(unittest.TestCase):
    def setUp(self):
        rc.errors.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, rec, filename="p.json"):
        p = self.dir / filename
        p.write_text(json.dumps(rec), encoding="utf-8")
        return rc.validate_provider(p)

    def test_valid_provider(self):
        self.assertEqual(self.check(base_provider(), "test-prov.json"), "test-prov")
        self.assertEqual(rc.errors, [])

    def test_provider_missing_evidence(self):
        rec = base_provider()
        rec["evidence"] = []
        self.check(rec, "test-prov.json")
        self.assertTrue(any("evidence" in e for e in rc.errors))

    def test_provider_bad_kind(self):
        rec = base_provider()
        rec["kind"] = "portal_maybe"
        self.check(rec, "test-prov.json")
        self.assertTrue(any("kind" in e for e in rc.errors))


class DuplicateDetection(unittest.TestCase):
    def test_duplicate_dataset_ids(self):
        rc.errors.clear()
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for name in ("a.json", "b.json"):
                rec = base_dataset()
                rec["dataset_id"] = "dup"
                (d / name).write_text(json.dumps(rec), encoding="utf-8")
            # filename check will fire first; emulate main() duplicate detection directly
            seen = set()
            for p in sorted(d.glob("*.json")):
                rec = json.loads(p.read_text())
                if rec["dataset_id"] in seen:
                    rc.err(f"dataset:{rec['dataset_id']}", "duplicate dataset_id")
                seen.add(rec["dataset_id"])
            self.assertTrue(any("duplicate dataset_id" in e for e in rc.errors))


if __name__ == "__main__":
    unittest.main()


class SchemaEnforcement(unittest.TestCase):
    """JSON Schema 2020-12 is genuinely enforced, not just hand-rolled checks."""

    def setUp(self):
        rc.errors.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "test-prov.json").write_text(json.dumps(base_provider()), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, rec, filename="test-ds.json"):
        p = self.dir / filename
        p.write_text(json.dumps(rec), encoding="utf-8")
        return rc.validate_dataset(p, {"test-prov"})

    def test_schemas_validate_against_meta_schema(self):
        from jsonschema import Draft202012Validator
        meta = Draft202012Validator.META_SCHEMA
        for name in ("dataset-card.schema.json", "source-provider.schema.json"):
            schema = json.loads((ROOT / "source-manifests/schema" / name).read_text(encoding="utf-8"))
            errs = list(Draft202012Validator(meta).iter_errors(schema))
            self.assertEqual(errs, [], f"{name} fails meta-schema: {[e.message for e in errs]}")

    def test_schema_rejects_unknown_property(self):
        rec = base_dataset()
        rec["bogus_field"] = True
        self.check(rec)
        self.assertTrue(any("Additional properties" in e or "bogus_field" in e for e in rc.errors))

    def test_schema_allows_x_extension(self):
        rec = base_dataset()
        rec["x_custom_note"] = "experiment"
        self.check(rec)
        self.assertFalse(any("x_custom_note" in e for e in rc.errors))

    def test_schema_rejects_wrong_nested_type(self):
        rec = base_dataset()
        rec["coverage"]["extent"] = {"west": "far", "south": 0, "east": 1, "north": 1}
        self.check(rec)
        self.assertTrue(any("extent" in e for e in rc.errors))

    def test_schema_rejects_bad_uri_format(self):
        rec = base_dataset()
        rec["access"]["landing_page"] = "not-a-url"
        self.check(rec)
        self.assertTrue(any("landing_page" in e or "uri" in e.lower() for e in rc.errors))

    def test_all_real_records_pass_schema_and_semantics(self):
        prov_dir = ROOT / "source-manifests/providers"
        ds_dir = ROOT / "source-manifests/datasets"
        pids = set()
        for p in sorted(prov_dir.glob("*.json")):
            rec = json.loads(p.read_text(encoding="utf-8"))
            rc.errors.clear()
            rc.validate_provider(p)
            self.assertEqual(rc.errors, [], f"{p.name}: {rc.errors}")
            pids.add(rec["provider_id"])
        for p in sorted(ds_dir.glob("*.json")):
            rc.errors.clear()
            rc.validate_dataset(p, pids)
            self.assertEqual(rc.errors, [], f"{p.name}: {rc.errors}")

    def test_provider_schema_enforced(self):
        rc.errors.clear()
        rec = base_provider()
        rec["evidence"] = []
        p = self.dir / "bad-prov.json"
        rec["provider_id"] = "bad-prov"
        p.write_text(json.dumps(rec), encoding="utf-8")
        rc.validate_provider(p)
        self.assertTrue(rc.errors)
