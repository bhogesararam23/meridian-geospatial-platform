"""GEO-0011 M9-B: per-unit rights admission. The fixtures are REAL records
from the live geoBoundaries ADM1 index (fetched 2026-12-05), trimmed."""
import json
import sys
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from meridian.acquire import downloader  # noqa: E402
from meridian.acquire.urlsafety import UrlSafetyError  # noqa: E402
from meridian.admission import units as U  # noqa: E402

GJ = "https://www.geoboundaries.org/data/snapshots/x/gbOpen/{}/ADM1/g.geojson"
PUBLIC_RESOLVER = lambda host, port: ["93.184.216.34"]


def rec(iso, lic, source, detail="", url=True):
    return {"boundaryISO": iso, "boundaryType": "ADM1", "boundaryID": f"{iso}-ADM1-1",
            "boundaryLicense": lic, "licenseDetail": detail, "boundarySource": source,
            "gjDownloadURL": GJ.format(iso) if url else ""}


NZL = rec("NZL", "Creative Commons Attribution 4.0 International (CC BY 4.0)", "NZ Stats")
CHE = rec("CHE", "Federal Office of Topography swisstopo License", "Federal Office of Topography swisstopo")
JPN = rec("JPN", "Open Data Commons Open Database License 1.0", "OpenStreetMap, Wambacher")
FRA = rec("FRA", "Etalab Open License 2.0", "Institut national de l'information géographique")
DEU = rec("DEU", "Data license Germany - Attribution - Version 2.0", "Federal Agency for Cartography and Geodesy")
CAN = rec("CAN", "Open Government Canada 2.0", "Statistics Canada (StatCan)", "Statistics Canada Open License Agreement")
SA3 = rec("XXA", "Creative Commons Attribution-ShareAlike 3.0 Unported", "Some source")
SA2 = rec("XXB", "Creative Commons Attribution-ShareAlike 2.0", "Some source")
CC0X = rec("XXC", "CC0 1.0 Universal (CC0 1.0) Public Domain Dedication", "Some source",
           "The second license is Public Domain")
PDN = rec("XXD", "Public Domain", "Some source", "N/A")
NAN = rec("XXE", "Creative Commons Attribution 4.0 (CC BY 4.0)", "Some source", "nan")
IGO = rec("NPL", "Creative Commons Attribution 3.0 Intergovernmental Organisations (CC BY 3.0 IGO)", "Survey Department of Nepal")
ODBL_NONOSM = rec("XXF", "Open Data Commons Open Database License 1.0", "IPUMS DHS")
NODL = rec("XXG", "", "Some source")
OSM_CCBY = rec("XXH", "Creative Commons Attribution 4.0 International (CC BY 4.0)", "geoBoundaries, OpenStreetMap")


class ClassifyTest(unittest.TestCase):
    def d(self, r):
        return U.classify_geoboundary(r)

    def test_open_attribution_licences_admitted(self):
        for r, lid in ((NZL, "CC-BY-4.0"), (FRA, "Etalab-2.0"), (DEU, "DL-DE-BY-2.0"),
                       (IGO, "CC-BY-3.0-IGO"),
                       (PDN, "PD"), (NAN, "CC-BY-4.0")):
            x = self.d(r)
            self.assertEqual((x["decision"], x["licence_id"], x["licence_domain"]),
                             ("admitted", lid, "open"), r["boundaryISO"])

    def test_detail_naming_a_different_licence_is_quarantined(self):
        # CAN declares Open Government Canada 2.0 but its detail cites the
        # "Statistics Canada Open License Agreement": two licences, so the
        # unit waits for a human rather than guessing they are equivalent.
        x = self.d(CAN)
        self.assertEqual((x["decision"], x["licence_id"]), ("quarantined", "OGL-Canada-2.0"))
        self.assertIn("reconcile", x["reason"])

    def test_custom_unreproduced_licence_is_quarantined(self):
        x = self.d(CHE)
        self.assertEqual(x["decision"], "quarantined")
        self.assertIsNone(x["licence_id"])
        self.assertIn("needs review", x["reason"])

    def test_osm_lineage_never_admitted_to_open(self):
        for r in (JPN, ODBL_NONOSM):
            x = self.d(r)
            self.assertEqual((x["decision"], x["licence_domain"]), ("quarantined", "osm"))
        # a permissive licence text does not launder an OSM-derived source
        x = self.d(OSM_CCBY)
        self.assertEqual((x["decision"], x["licence_domain"]), ("quarantined", "osm"))

    def test_sharealike_quarantined_not_read_as_plain_attribution(self):
        for r in (SA3, SA2):
            x = self.d(r)
            self.assertEqual((x["decision"], x["licence_domain"]), ("quarantined", "sharealike"))

    def test_conflicting_detail_quarantines(self):
        x = self.d(CC0X)
        self.assertEqual(x["decision"], "quarantined")
        self.assertIn("reconcile", x["reason"])

    def test_empty_licence_and_missing_url_quarantined(self):
        self.assertEqual(self.d(NODL)["decision"], "quarantined")
        self.assertEqual(self.d(rec("XXI", NZL["boundaryLicense"], "x", url=False))["decision"],
                         "quarantined")

    def test_consistent_detail_admitted(self):
        x = self.d(rec("XXJ", "Creative Commons Attribution 4.0 International (CC BY 4.0)",
                       "x", "CC-BY 4.0"))
        self.assertEqual(x["decision"], "admitted")

    def test_noncommercial_and_noderivatives_are_quarantined_whatever_the_word_order(self):
        for lic in ("Creative Commons Attribution 4.0 NonCommercial",
                    "Creative Commons Attribution-NonCommercial 4.0 International",
                    "Creative Commons Attribution-NoDerivs 4.0", "CC BY-NC-ND 4.0",
                    "Creative Commons Attribution 3.0 Non-Commercial", "CC0 research only"):
            x = self.d(rec("XNC", lic, "Some source"))
            self.assertEqual(x["decision"], "quarantined", lic)
            self.assertIn("restricts", x["reason"])
        # NC text in the free-text detail also blocks an otherwise open licence
        self.assertEqual(self.d(rec("XNC", NZL["boundaryLicense"], "x", "Non-commercial use only"))["decision"],
                         "quarantined")

    def test_download_url_must_match_admitted_url_exactly(self):
        admitted = GJ.format("NZL")
        self.assertTrue(U.admission_url_matches(admitted, admitted))
        self.assertFalse(U.admission_url_matches(GJ.format("CHE"), admitted))
        self.assertFalse(U.admission_url_matches(
            "https://www.geoboundaries.org/x?y=/gbOpen/NZL/ADM1/", admitted))
        self.assertFalse(U.admission_url_matches(
            "https://www.geoboundaries.org/a/../b/gbOpen/NZL/ADM1/x.geojson",
            admitted))
        self.assertFalse(U.admission_url_matches(
            "https://evil.example/gbOpen/NZL/ADM1/", admitted))

    def test_index_fetch_rejects_oversize_and_bad_redirect(self):
        body = json.dumps([NZL]).encode()
        huge = body * ((U.GEOBOUNDARIES_INDEX_MAX_BYTES // len(body)) + 1)

        with self.assertRaises(downloader.DownloadTooLarge):
            U.fetch_geoboundaries_index("ADM1", fetch=lambda u: huge)

        class _FakeStream:
            def __init__(self, data):
                self._data = data

            def read(self, n=-1):
                if not self._data:
                    return b""
                if n < 0:
                    out, self._data = self._data, b""
                else:
                    out, self._data = self._data[:n], self._data[n:]
                return out

            def close(self):
                pass

        def redirect_opener(url, timeout):
            raise urllib.error.HTTPError(
                url, 302, "Found",
                {"Location": "https://192.168.0.1/x"}, None)

        with self.assertRaises(UrlSafetyError):
            downloader.fetch_bytes("https://example.com/start",
                                   opener=redirect_opener,
                                   resolver=PUBLIC_RESOLVER,
                                   max_bytes=U.GEOBOUNDARIES_INDEX_MAX_BYTES)

        def ok_opener(url, timeout):
            return _FakeStream(body), {"Content-Type": "application/json"}

        got = downloader.fetch_bytes(
            "https://example.com/index.json",
            opener=ok_opener, resolver=PUBLIC_RESOLVER,
            max_bytes=U.GEOBOUNDARIES_INDEX_MAX_BYTES)
        self.assertEqual(got, body)

    def test_survey_counts(self):
        dec = [self.d(r) for r in (NZL, CHE, JPN, FRA)]
        s = U.survey(dec)
        self.assertEqual((s["units"], s["admitted"], s["quarantined"]), (4, 2, 2))
        self.assertIn("quarantined/osm/ODbL-1.0", s["breakdown"])

    def test_fetch_is_validated_and_hashed(self):
        body = json.dumps([NZL]).encode()
        recs, sha, url = U.fetch_geoboundaries_index("ADM1", fetch=lambda u: body)
        self.assertEqual(len(recs), 1)
        self.assertEqual(len(sha), 64)
        self.assertTrue(url.endswith("/ALL/ADM1/"))
        with self.assertRaises(ValueError):
            U.fetch_geoboundaries_index("../ADM1", fetch=lambda u: body)


@requires_pg
class AdmissionGateTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.conn.commit()
        self.base = json.loads((ROOT / "source-manifests/datasets/geoboundaries.json").read_text())

    def _record(self, *recs):
        dec = [U.classify_geoboundary(r) for r in recs]
        U.record_admissions(self.conn, "geoboundaries", dec, index_url="https://x/ALL/ADM1/",
                            index_sha256="a" * 64)
        self.conn.commit()

    def test_dataset_level_card_is_not_acquirable(self):
        from meridian.acquire.policy import check_eligibility
        self.assertTrue(check_eligibility(self.base),
                        "the blanket card must not pass the acquisition gate")

    def test_admitted_unit_passes_and_carries_its_own_licence(self):
        from meridian.acquire.policy import check_eligibility
        self._record(NZL)
        card = U.admitted_unit_card(self.conn, self.base, "NZL-ADM1", GJ.format("NZL"))
        self.assertEqual(check_eligibility(card), [])
        self.assertEqual(card["licence"]["spdx_id"], "CC-BY-4.0")
        self.assertEqual(card["licence"]["scope"], "asset")
        self.assertEqual(card["admission_status"], "accepted_with_restrictions")
        adm = U.current_admission(self.conn, "geoboundaries", "NZL-ADM1")
        decided = adm["decided_at"].strftime("%Y-%m-%d")
        self.assertEqual(card["licence"]["verification"]["status"], "unverified")
        self.assertEqual(card["evaluation_status"], "under_evaluation")
        self.assertEqual(card["admitted_unit"]["basis"], "rule_based")
        self.assertEqual(card["licence"]["verification"]["evaluated_at"], decided)
        self.assertEqual(card["admitted_unit"]["decided_at"], decided)
        lic_ev = [e for e in card["evidence"]
                  if e.get("result") == "ok" and "licence" in (e.get("supports") or [])]
        self.assertTrue(lic_ev)
        self.assertEqual(lic_ev[-1]["checked_at"], decided)
        self.assertNotEqual(card["admitted_unit"]["assembled_at"], "")

    def test_stale_admission_forces_resurvey(self):
        self._record(NZL)
        self.conn.execute(
            "UPDATE unit_admissions SET decided_at = decided_at - interval '120 days'"
            " WHERE unit_key='NZL-ADM1'")
        self.conn.commit()
        with self.assertRaises(PermissionError) as cm:
            U.admitted_unit_card(self.conn, self.base, "NZL-ADM1", GJ.format("NZL"))
        self.assertIn("re-run", str(cm.exception).lower())

    def test_quarantined_and_unknown_units_are_refused(self):
        self._record(CHE, JPN)
        for unit in ("CHE-ADM1", "JPN-ADM1", "ZZZ-ADM1"):
            with self.assertRaises(PermissionError, msg=unit):
                U.admitted_unit_card(self.conn, self.base, unit, GJ.format("X"))

    def test_wrong_download_url_refused_for_admitted_unit(self):
        self._record(NZL)
        with self.assertRaises(PermissionError):
            U.admitted_unit_card(self.conn, self.base, "NZL-ADM1", GJ.format("CHE"))

    def test_latest_decision_rules_history_is_kept(self):
        self._record(CHE)
        lic = dict(CHE, boundaryLicense="Creative Commons Attribution 4.0 International (CC BY 4.0)")
        self._record(lic)
        self.assertEqual(U.current_admission(self.conn, "geoboundaries", "CHE-ADM1")["decision"], "admitted")
        n = self.conn.execute("SELECT count(*) FROM unit_admissions WHERE unit_key='CHE-ADM1'").fetchone()[0]
        self.assertEqual(n, 2)

    def test_acquire_accepts_a_unit_card_and_still_gates(self):
        # acquire(card=…) must run the same fail-closed gate on the supplied card
        import tempfile
        from meridian.acquire.engine import acquire
        from meridian.acquire.policy import PolicyDenied
        from meridian.archive.store import ArchiveStore
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(PolicyDenied):
                acquire("geoboundaries", ArchiveStore(t), card=self.base,
                        url_override=GJ.format("NZL"))


class RuleBasedCardOfflineTest(unittest.TestCase):
    """Policy / ledger behaviour without Postgres."""

    def _rule_based_card(self, *, decided_at: str = "2026-12-05") -> dict:
        card = json.loads((ROOT / "source-manifests/datasets/geoboundaries.json").read_text())
        card["licence_domain"] = "open"
        card["admission_status"] = "accepted_with_restrictions"
        card["evaluation_status"] = "under_evaluation"
        card["licence"] = {
            "name": NZL["boundaryLicense"], "spdx_id": "CC-BY-4.0", "scope": "asset",
            "licence_url": "https://x/ALL/ADM1/",
            "attribution": "geoBoundaries: NZL-ADM1",
            "restrictions": ["Attribution to the unit's national source required"],
            "verification": {"status": "unverified", "method": U.METHOD,
                             "evaluated_at": decided_at, "reviewed_by": "meridian-admission-rules"},
        }
        card["admitted_unit"] = {
            "unit_key": "NZL-ADM1", "basis": "rule_based",
            "decided_at": decided_at, "assembled_at": "2026-12-15",
            "index_sha256": "a" * 64, "index_url": "https://x/ALL/ADM1/",
        }
        card["evidence"] = [{
            "url": "https://x/ALL/ADM1/", "supports": ["licence"], "result": "ok",
            "checked_at": decided_at,
        }]
        card["access"] = dict(card.get("access") or {},
                              download_urls=[{"url": GJ.format("NZL"), "format": "GeoJSON",
                                               "access": "direct"}],
                              availability="available", auth_required="none")
        return card

    def test_rule_based_card_passes_without_verified_label(self):
        from meridian.acquire.policy import check_eligibility
        card = self._rule_based_card()
        self.assertEqual(check_eligibility(card), [])

    def test_stale_rule_based_card_denied_by_policy(self):
        from meridian.acquire.policy import check_eligibility
        card = self._rule_based_card(decided_at="2020-01-01")
        reasons = check_eligibility(card)
        self.assertTrue(any("re-survey" in r for r in reasons))

    def test_acquire_ledgers_rights_card_hash(self):
        import tempfile
        from meridian.acquire.engine import acquire
        from meridian.archive.store import ArchiveStore
        card = self._rule_based_card()
        digest = U.card_digest(card)
        body = json.dumps({"type": "FeatureCollection", "features": []}).encode()
        with tempfile.TemporaryDirectory() as t:
            gj = Path(t) / "u.geojson"
            gj.write_bytes(body)
            store = ArchiveStore(t)
            out = acquire("geoboundaries", store, card=card, allow_file=True,
                          url_override=gj.as_uri())
            self.assertEqual(out["manifest"]["rights_card_sha256"], digest)
            ops = [e for e in store.ledger_entries() if e.get("op") in ("put", "acquire")]
            self.assertTrue(ops)
            self.assertEqual(ops[-1].get("meta", {}).get("acquisition_card_sha256"), digest)


if __name__ == "__main__":
    unittest.main()
