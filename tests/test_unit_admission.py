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
from datetime import UTC  # noqa: E402

GJ = "https://www.geoboundaries.org/data/snapshots/x/gbOpen/{}/ADM1/g.geojson"


def public_resolver(host, port):
    return ["93.184.216.34"]


PUBLIC_RESOLVER = public_resolver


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

    def test_osm_source_spellings_beyond_openstreetmap_substring(self):
        # review #195 / I1-2: "OSM", "Open Street Map", hostnames and
        # mixed spellings must all force the osm licence domain.
        for src in ("OSM", "Open Street Map", "openstreetmap.org",
                    "Geofabrik OSM extract", "OpenStreetMap contributors"):
            x = self.d(rec("XXS", NZL["boundaryLicense"], src))
            self.assertEqual((x["decision"], x["licence_domain"]),
                             ("quarantined", "osm"), src)

    def test_osm_substring_inside_unrelated_words_does_not_match(self):
        # \b boundaries: 'osm' inside a longer word is not OSM lineage.
        for src in ("Cosmographer Institute", "Osmosis Data Cooperative",
                    "NZ Stats"):
            x = self.d(rec("XXT", NZL["boundaryLicense"], src))
            self.assertEqual((x["decision"], x["licence_domain"]),
                             ("admitted", "open"), src)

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


class _StubAdmissionConn:
    """Minimal in-memory DB stub for offline #56 admission evidence tests."""

    def __init__(self, row):
        self._row = row

    def execute(self, sql, params=()):
        return self

    def fetchone(self):
        return self._row


class AdmissionEvidenceHonestyTest(unittest.TestCase):
    """Issue #56 / GEO-0015 Workstream E: rule-based admission is not 'verified'
    and evidence is dated at observation time, not at card-use time."""

    def setUp(self):
        self.base = json.loads(
            (ROOT / "source-manifests/datasets/geoboundaries.json").read_text(encoding="utf-8")
        )
        self.schema = json.loads(
            (ROOT / "source-manifests/schema/dataset-card.schema.json").read_text(encoding="utf-8")
        )

    def _row(self, *, verification_status="rule_admitted",
             observed_at="2025-11-03T10:15:00Z",
             decided_at="2025-11-03T10:16:00Z",
             expires_at="2026-05-02T10:15:00Z",
             requires_re_evaluation=False,
             rule_version=U.RULE_VERSION):
        return (
            "admitted", "open", "CC-BY-4.0",
            "Creative Commons Attribution 4.0 International (CC BY 4.0)",
            "recognised open licence; " + U.METHOD,
            "NZL-ADM1-1", GJ.format("NZL"),
            "https://www.geoboundaries.org/api/current/gbOpen/ALL/ADM1/",
            "b" * 64, decided_at,
            verification_status, rule_version, observed_at, expires_at,
            U.LICENCE_DOC_URLS["CC-BY-4.0"], "c" * 64,
            requires_re_evaluation,
        )

    def test_rule_based_card_is_rule_admitted_and_dated_at_observation(self):
        from datetime import datetime
        from meridian.acquire.policy import check_eligibility

        conn = _StubAdmissionConn(self._row())
        now_fresh = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
        card = U.admitted_unit_card(
            conn, self.base, "NZL-ADM1", GJ.format("NZL"), now=now_fresh
        )
        ver = card["licence"]["verification"]
        self.assertEqual(ver["status"], "rule_admitted")
        self.assertNotEqual(ver["status"], "verified")
        self.assertEqual(card["evaluation_status"], "rule_admitted")
        self.assertEqual(ver["evaluated_at"], "2025-11-03")
        self.assertEqual(ver["observed_at"], "2025-11-03T10:15:00Z")
        self.assertEqual(ver["decided_at"], "2025-11-03T10:16:00Z")
        self.assertEqual(ver["rule_version"], U.RULE_VERSION)
        self.assertEqual(card["licence"]["licence_url"], U.LICENCE_DOC_URLS["CC-BY-4.0"])
        ev = card["evidence"][-1]
        self.assertEqual(ev["checked_at"], "2025-11-03")
        self.assertEqual(ev["observed_at"], "2025-11-03T10:15:00Z")
        self.assertEqual(ev["sha256"], "c" * 64)
        self.assertEqual(check_eligibility(card, now=now_fresh), [])

        # Schema-valid against dataset-card.schema.json
        import jsonschema
        jsonschema.validate(instance=card, schema=self.schema)

    def test_stale_admission_is_refused_fail_closed(self):
        from datetime import datetime
        from meridian.acquire.policy import check_eligibility

        conn = _StubAdmissionConn(self._row(expires_at="2026-01-01T00:00:00Z"))
        after_expiry = datetime(2026, 1, 2, 0, 0, tzinfo=UTC)
        with self.assertRaises(PermissionError):
            U.admitted_unit_card(
                conn, self.base, "NZL-ADM1", GJ.format("NZL"), now=after_expiry
            )
        # Even if materialized earlier, policy gate also rejects expired card
        before_expiry = datetime(2025, 12, 31, 0, 0, tzinfo=UTC)
        card = U.admitted_unit_card(
            conn, self.base, "NZL-ADM1", GJ.format("NZL"), now=before_expiry
        )
        reasons = check_eligibility(card, now=after_expiry)
        self.assertTrue(any("expired" in r for r in reasons), reasons)

    def test_re_evaluation_flag_and_unverified_status_refused(self):
        from datetime import datetime

        now_fresh = datetime(2026, 1, 15, tzinfo=UTC)
        with self.assertRaises(PermissionError):
            U.admitted_unit_card(
                _StubAdmissionConn(self._row(requires_re_evaluation=True)),
                self.base, "NZL-ADM1", GJ.format("NZL"), now=now_fresh,
            )
        with self.assertRaises(PermissionError):
            U.admitted_unit_card(
                _StubAdmissionConn(self._row(verification_status="unverified")),
                self.base, "NZL-ADM1", GJ.format("NZL"), now=now_fresh,
            )

    def test_blanket_dataset_rule_admitted_card_denied_by_policy(self):
        from datetime import datetime
        from meridian.acquire.policy import check_eligibility

        now_fresh = datetime(2026, 1, 15, tzinfo=UTC)
        card = U.admitted_unit_card(
            _StubAdmissionConn(self._row()),
            self.base, "NZL-ADM1", GJ.format("NZL"), now=now_fresh,
        )
        card["licence"]["scope"] = "dataset"
        reasons = check_eligibility(card, now=now_fresh)
        self.assertTrue(any("asset scope" in r for r in reasons), reasons)

    def test_independently_verified_maps_to_verified(self):
        from datetime import datetime
        from meridian.acquire.policy import check_eligibility

        now_fresh = datetime(2026, 1, 15, tzinfo=UTC)
        card = U.admitted_unit_card(
            _StubAdmissionConn(self._row(verification_status="independently_verified")),
            self.base, "NZL-ADM1", GJ.format("NZL"), now=now_fresh,
        )
        self.assertEqual(card["licence"]["verification"]["status"], "verified")
        self.assertEqual(card["evaluation_status"], "verified")
        self.assertEqual(check_eligibility(card, now=now_fresh), [])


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
        self.assertEqual(card["licence"]["verification"]["status"], "rule_admitted")
        self.assertEqual(card["evaluation_status"], "rule_admitted")
        self.assertEqual(card["admission_status"], "accepted_with_restrictions")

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


class _RecordingConn:
    """Captures INSERT attempts; no real DB needed for guard tests."""

    def __init__(self):
        self.calls = 0

    def execute(self, sql, params=()):
        self.calls += 1
        return self


class AdmissionTrustBoundaryTest(unittest.TestCase):
    """review #195 / I1-3: record_admissions must not let a caller mint
    'independently_verified' (or any unlisted status) without the explicit
    privileged flag."""

    def _decisions(self):
        return [U.classify_geoboundary(NZL)]

    def test_independently_verified_requires_privileged_flag(self):
        conn = _RecordingConn()
        with self.assertRaises(ValueError):
            U.record_admissions(conn, "geoboundaries", self._decisions(),
                                index_url="https://x/", index_sha256="a" * 64,
                                verification_status="independently_verified")
        self.assertEqual(conn.calls, 0, "nothing may be persisted")

    def test_unknown_verification_status_rejected(self):
        conn = _RecordingConn()
        with self.assertRaises(ValueError):
            U.record_admissions(conn, "geoboundaries", self._decisions(),
                                index_url="https://x/", index_sha256="a" * 64,
                                verification_status="verified")
        self.assertEqual(conn.calls, 0)

    def test_privileged_path_records_independently_verified(self):
        conn = _RecordingConn()
        n = U.record_admissions(conn, "geoboundaries", self._decisions(),
                                index_url="https://x/", index_sha256="a" * 64,
                                verification_status="independently_verified",
                                allow_independent_verification=True)
        self.assertEqual(n, 1)
        self.assertEqual(conn.calls, 1)

    def test_default_statuses_still_recordable(self):
        conn = _RecordingConn()
        n = U.record_admissions(conn, "geoboundaries", self._decisions(),
                                index_url="https://x/", index_sha256="a" * 64)
        self.assertEqual(n, 1)


class _ExtractCtx:
    """Minimal stage context; extract() fails before engine/archive access
    for every case exercised here."""

    def __init__(self, conn, inp, prior=None):
        self.conn = conn
        self.input = inp
        self.prior_outputs = prior or {}
        self.workflow_id = "wf-test"
        self.engine = self


def _adm_row(*, expires_at="2099-01-01T00:00:00Z", requires_re_evaluation=False):
    return (
        "admitted", "open", "CC-BY-4.0",
        "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "recognised open licence; " + U.METHOD,
        "NZL-ADM1-1", GJ.format("NZL"),
        "https://www.geoboundaries.org/api/current/gbOpen/ALL/ADM1/",
        "b" * 64, "2026-01-01T00:00:00Z",
        "rule_admitted", U.RULE_VERSION, "2026-01-01T00:00:00Z",
        expires_at, U.LICENCE_DOC_URLS["CC-BY-4.0"], "c" * 64,
        requires_re_evaluation,
    )


class ExtractStageAdmissionGuardTest(unittest.TestCase):
    """review #195 / I1-1: the extract stage must enforce the same
    staleness / re-evaluation gates as admitted_unit_card."""

    def setUp(self):
        import tempfile
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        ds = Path(self._td.name) / "datasets"
        ds.mkdir()
        card = json.loads(
            (ROOT / "source-manifests/datasets/geoboundaries.json")
            .read_text(encoding="utf-8"))
        (ds / "geoboundaries.json").write_text(json.dumps(card))
        self.ds_dir = str(ds)

    def _ctx(self, row):
        inp = {"dataset_id": "geoboundaries", "unit_key": "NZL-ADM1",
               "licence_domain": "open", "adapter": "geojson",
               "datasets_dir": self.ds_dir,
               "archive_root": str(Path(self._td.name) / "arc")}
        return _ExtractCtx(_StubAdmissionConn(row), inp)

    def test_fresh_admission_passes_the_guard(self):
        from meridian.pipeline import stages
        from meridian.workflow.errors import PermanentError
        ctx = self._ctx(_adm_row())
        # the admission guard passes; the stage then fails later only
        # because no acquire output exists in this offline harness
        with self.assertRaises(PermanentError) as cm:
            stages.extract(ctx)
        self.assertIn("requires acquire output", str(cm.exception))

    def test_re_evaluation_flag_blocks_extract(self):
        from meridian.pipeline import stages
        from meridian.workflow.errors import PermanentError
        with self.assertRaises(PermanentError) as cm:
            stages.extract(self._ctx(_adm_row(requires_re_evaluation=True)))
        self.assertIn("re-evaluation", str(cm.exception))

    def test_expired_admission_blocks_extract(self):
        from meridian.pipeline import stages
        from meridian.workflow.errors import PermanentError
        with self.assertRaises(PermanentError) as cm:
            stages.extract(self._ctx(_adm_row(expires_at="2020-01-01T00:00:00Z")))
        self.assertIn("expired", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
