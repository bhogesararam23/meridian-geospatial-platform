"""GEO-0011 M9-C: bounded-memory resumable GeoNames staging.
DB-backed; skips without PostGIS."""
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.ingest import geonames_bulk as gb
from meridian.extract import geonames as gn

DS = "geonames-test"


def _feature(gid, name, lat, lon, cc="CH", fc="P", code="PPL", pop=1000,
             alts=""):
    return "\t".join([str(gid), name, name, alts, str(lat), str(lon), fc,
                      code, cc, "", "01", "", "", "", str(pop), "", "",
                      "Europe/Zurich", "2024-01-01"])


def _zip(path, member, lines, extra=None):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(member, "\n".join(lines) + "\n")
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _seed(conn):
    conn.execute("INSERT INTO sources (source_id, record) VALUES"
                 " ('src-gn','{}') ON CONFLICT DO NOTHING")
    conn.execute("INSERT INTO datasets (dataset_id, provider_id, record)"
                 " VALUES (%s,'src-gn','{}'::jsonb) ON CONFLICT DO NOTHING",
                 (DS,))
    conn.commit()


class WkbParityTest(unittest.TestCase):
    def test_fast_point_wkb_matches_canonical_encoder(self):
        from meridian.canonical.geometry import geojson_to_wkb
        for lon, lat in [(8.5, 46.7), (-179.99, -89.5), (0.0, 0.0),
                         (151.2093, -33.8688)]:
            self.assertEqual(
                gb._wkb_point(lon, lat),
                geojson_to_wkb({"type": "Point",
                                "coordinates": [lon, lat]}).hex())


@requires_pg
class StageFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        _seed(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lines = [_feature(1000 + i, f"Place{i}", 46 + i / 1000,
                               8 + i / 1000, alts="Alt%d,Bis%d" % (i, i))
                      for i in range(25)]
        self.zip = Path(self.tmp.name) / "all.zip"
        self.sha = _zip(self.zip, "allCountries.txt", self.lines,
                        extra={"readme.txt": "decoy"})

    def tearDown(self):
        self.conn.close()

    def _stage(self, **kw):
        return gb.stage_features(
            self.conn, self.zip, dataset_id=DS, snapshot_sha256=self.sha,
            licence_domain="open", batch_size=kw.pop("batch_size", 10), **kw)

    def _rows(self):
        return self.conn.execute(
            "SELECT source_native_id, attributes, geometry_wkb, run_id"
            " FROM source_records WHERE dataset_id=%s ORDER BY"
            " source_native_id", (DS,)).fetchall()

    def test_full_stage_and_parity_with_row_adapter(self):
        res = self._stage()
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["rows_inserted"], 25)
        self.assertEqual(res["lines_done"], 25)
        rows = self._rows()
        self.assertEqual(len(rows), 25)
        # same attributes the in-memory adapter produces
        recs, _ = gn.extract_geonames(self.zip.read_bytes())
        want = {r.source_native_id: r.attributes for r in recs}
        for nid, attrs, wkb, _ in rows:
            self.assertEqual(attrs, want[nid])
            self.assertEqual(len(bytes(wkb)), 21)
        run = self.conn.execute(
            "SELECT status, records_seen, records_accepted FROM"
            " extraction_runs").fetchone()
        self.assertEqual(run, ("completed", 25, 25))

    def test_interrupt_then_resume_equals_uninterrupted(self):
        part = self._stage(max_batches=1)
        self.assertTrue(part["interrupted"])
        self.assertEqual(part["status"], "running")
        self.assertEqual(part["lines_done"], 10)
        self.assertEqual(len(self._rows()), 10)
        # durability: a *different* connection must already see the batch
        # (guards against batches living in an uncommitted outer txn)
        other = fresh_conn()
        try:
            self.assertEqual(other.execute(
                "SELECT count(*) FROM source_records").fetchone()[0], 10)
            self.assertEqual(other.execute(
                "SELECT lines_done FROM ingest_checkpoints").fetchone()[0],
                10)
        finally:
            other.close()
        fin = self._stage()
        self.assertEqual(fin["resumed_from"], 10)
        self.assertEqual(fin["status"], "completed")
        self.assertEqual(fin["rows_inserted"], 25)
        resumed = self._rows()
        # an uninterrupted load into a clean DB must be identical
        truncate_canonical(self.conn)
        _seed(self.conn)
        self._stage()
        clean = self._rows()
        strip = lambda rows: [(n, a, bytes(w)) for n, a, w, _ in rows]  # noqa
        self.assertEqual(strip(resumed), strip(clean))

    def test_failure_midway_keeps_cursor_and_resumes(self):
        calls = {"n": 0}
        real = gb._wkb_point

        def flaky(lon, lat):
            calls["n"] += 1
            if calls["n"] == 13:        # inside the second batch
                raise RuntimeError("boom")
            return real(lon, lat)

        with mock.patch.object(gb, "_wkb_point", flaky):
            with self.assertRaises(RuntimeError):
                self._stage()
        job = gb.list_jobs(self.conn, DS)[0]
        self.assertEqual(job["status"], "failed")
        self.assertIn("boom", job["error"])
        self.assertEqual(job["lines_done"], 10)       # batch 1 committed
        self.assertEqual(len(self._rows()), 10)       # batch 2 rolled back
        fin = self._stage()
        self.assertEqual(fin["status"], "completed")
        self.assertIsNone(fin["error"])
        self.assertEqual(len(self._rows()), 25)

    def test_completed_job_is_noop(self):
        self._stage()
        again = self._stage()
        self.assertTrue(again["noop"])
        self.assertEqual(len(self._rows()), 25)

    def test_restage_other_job_is_idempotent(self):
        self._stage()
        res = self._stage(country_filter=["CH"])      # different job key
        self.assertEqual(res["rows_inserted"], 0)
        self.assertEqual(res["rows_duplicate"], 25)
        self.assertEqual(len(self._rows()), 25)

    def test_hash_mismatch_refused(self):
        with self.assertRaises(ValueError):
            gb.stage_features(self.conn, self.zip, dataset_id=DS,
                              snapshot_sha256="0" * 64,
                              licence_domain="open")
        self.assertEqual(len(self._rows()), 0)

    def test_filters_reject_and_accounting(self):
        lines = list(self.lines)
        lines.insert(3, "garbage\tonly\tthree")
        lines.insert(5, _feature(9001, "BadLat", 99.0, 8.0))
        lines.insert(7, _feature(9002, "Nul\x00Name", 46.0, 8.0))
        lines.insert(9, _feature(9003, "Elsewhere", 1.0, 2.0, cc="FR"))
        lines.insert(11, "")
        sha = _zip(self.zip, "allCountries.txt", lines)
        res = gb.stage_features(
            self.conn, self.zip, dataset_id=DS, snapshot_sha256=sha,
            licence_domain="open", country_filter=["CH"], batch_size=7)
        self.assertEqual(res["rows_rejected"], 2)     # 3 cols + bad lat
        self.assertEqual(res["rows_filtered"], 1)     # FR
        self.assertEqual(res["rows_inserted"], 26)    # 25 + NUL one
        self.assertEqual(res["rows_seen"], 29)        # blank line excluded
        self.assertEqual(res["lines_done"], 30)
        self.assertEqual(
            res["rows_seen"], res["rows_inserted"] + res["rows_duplicate"]
            + res["rows_rejected"] + res["rows_filtered"])
        nul = self.conn.execute(
            "SELECT attributes->>'name' FROM source_records WHERE"
            " source_native_id='9002'").fetchone()[0]
        self.assertEqual(nul, "NulName")

    def test_concurrent_worker_is_refused(self):
        other = fresh_conn()
        try:
            key = gb._job_key("geonames_features", DS, self.sha,
                              "allCountries.txt",
                              {"countries": None, "classes": None,
                               "min_pop": None})
            other.execute("SELECT pg_advisory_lock(%s)", (gb._lock_id(key),))
            with self.assertRaises(gb.IngestBusy):
                self._stage()
        finally:
            other.close()

    def test_licence_domain_is_recorded_verbatim(self):
        self._stage()
        doms = {r[0] for r in self.conn.execute(
            "SELECT DISTINCT licence_domain FROM source_records").fetchall()}
        self.assertEqual(doms, {"open"})


@requires_pg
class StageAltNamesTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        _seed(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        feats = [_feature(1, "Zurich", 47.37, 8.54),
                 _feature(2, "Bern", 46.95, 7.45)]
        self.fzip = Path(self.tmp.name) / "all.zip"
        self.fsha = _zip(self.fzip, "allCountries.txt", feats)
        alt = ["\t".join(x) for x in [
            ["10", "1", "de", "Zürich", "1", "", "", "", "", ""],
            ["11", "1", "ja", "チューリッヒ", "", "", "", "", "", ""],
            ["12", "1", "post", "8000", "", "", "", "", "", ""],
            ["13", "2", "fr", "Berne", "", "1", "", "", "", ""],
            ["14", "2", "en", "Old Bern", "", "", "", "1", "1500", "1800"],
            ["15", "999", "en", "Orphan", "", "", "", "", "", ""],
            ["bad", "2", "en", "x", "", "", "", "", "", ""],
            ["16", "2", "en", "", "", "", "", "", "", ""],
        ]]
        self.azip = Path(self.tmp.name) / "alt.zip"
        self.asha = _zip(self.azip, "alternateNamesV2.txt", alt,
                         extra={"iso-languagecodes.txt": "x"})

    def tearDown(self):
        self.conn.close()

    def test_alt_names_staged_with_flags_orphans_and_reconcile(self):
        gb.stage_features(self.conn, self.fzip, dataset_id=DS,
                          snapshot_sha256=self.fsha, licence_domain="open")
        res = gb.stage_alt_names(
            self.conn, self.azip, dataset_id=DS, snapshot_sha256=self.asha,
            licence_domain="open", batch_size=3)
        self.assertEqual(res["rows_inserted"], 6)
        self.assertEqual(res["rows_rejected"], 2)
        rows = {r[0]: r for r in self.conn.execute(
            "SELECT alt_name_id, source_native_id, lang, name, is_preferred,"
            " is_short, is_historic, valid_from, valid_to, licence_domain"
            " FROM source_alt_names").fetchall()}
        self.assertEqual(rows[10][2:5], ("de", "Zürich", True))
        self.assertEqual(rows[11][3], "チューリッヒ")
        self.assertEqual(rows[12][2], "post")       # verbatim, not dropped
        self.assertTrue(rows[13][5])
        self.assertEqual(rows[14][6:9], (True, "1500", "1800"))
        self.assertEqual({r[9] for r in rows.values()}, {"open"})
        rec = gb.reconcile(self.conn, dataset_id=DS,
                           feature_snapshot=self.fsha,
                           alt_snapshot=self.asha)
        self.assertEqual(rec["alt_orphans"], 1)
        self.assertTrue(rec["ok"], rec)

    def test_alt_resume_equivalence(self):
        gb.stage_alt_names(self.conn, self.azip, dataset_id=DS,
                           snapshot_sha256=self.asha, licence_domain="open",
                           batch_size=2, max_batches=1)
        fin = gb.stage_alt_names(
            self.conn, self.azip, dataset_id=DS, snapshot_sha256=self.asha,
            licence_domain="open", batch_size=2)
        self.assertEqual(fin["resumed_from"], 2)
        self.assertEqual(fin["rows_inserted"], 6)
        n = self.conn.execute(
            "SELECT count(*) FROM source_alt_names").fetchone()[0]
        self.assertEqual(n, 6)


if __name__ == "__main__":
    unittest.main()


@requires_pg
class MaterializeRegionTest(unittest.TestCase):
    """Region-scoped derived staging (ingest/region.py)."""

    def setUp(self):
        from meridian.ingest import region
        self.region = region
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        _seed(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        feats = [_feature(1, "Zurich", 47.37, 8.54, cc="CH", pop=400000),
                 _feature(2, "Bern", 46.95, 7.45, cc="CH", pop=130000),
                 _feature(3, "Hamlet", 46.5, 7.0, cc="CH", pop=12),
                 _feature(4, "Lake", 46.4, 6.5, cc="CH", fc="H",
                          code="LK", pop=0),
                 _feature(5, "Paris", 48.85, 2.35, cc="FR", pop=2000000)]
        fz = Path(self.tmp.name) / "all.zip"
        self.fsha = _zip(fz, "allCountries.txt", feats)
        alts, n = [], 100

        def alt(gid, lang, name, pref="", short="", hist=""):
            nonlocal n
            n += 1
            alts.append("\t".join([str(n), str(gid), lang, name, pref,
                                   short, "", hist, "", ""]))
        for i in range(5):                       # 5 'de' names for Zurich
            alt(1, "de", f"Zürich{i}", pref="1" if i == 4 else "")
        alt(1, "ja", "チューリッヒ")
        alt(1, "wkdt", "Q72")                    # identifier — excluded
        alt(1, "link", "https://en.wikipedia.org/wiki/Z")
        alt(1, "post", "8000")                   # postal — excluded
        alt(1, "iata", "ZRH")                    # kept, untagged
        alt(2, "fr", "Berne", hist="1")
        az = Path(self.tmp.name) / "alt.zip"
        self.asha = _zip(az, "alternateNamesV2.txt", alts)
        gb.stage_features(self.conn, fz, dataset_id=DS,
                          snapshot_sha256=self.fsha, licence_domain="open")
        gb.stage_alt_names(self.conn, az, dataset_id=DS,
                           snapshot_sha256=self.asha, licence_domain="open")

    def tearDown(self):
        self.conn.close()

    def _mat(self, **kw):
        kw.setdefault("feature_classes", ["P"])
        kw.setdefault("alt_snapshot", self.asha)
        return self.region.materialize_region(
            self.conn, dataset_id=DS, feature_snapshot=self.fsha,
            licence_domain="open", countries=["CH"], **kw)

    def _attrs(self, gid):
        return self.conn.execute(
            "SELECT attributes FROM source_records WHERE dataset_id=%s AND"
            " adapter LIKE 'geonames-staged:%%' AND source_native_id=%s",
            (DS, gid)).fetchone()[0]

    def test_scope_filters_country_and_class(self):
        out = self._mat()
        self.assertEqual(out["records_in_region"], 3)   # CH, class P only
        self.assertTrue(out["adapter"].startswith("geonames-staged:"))
        ids_ = {r[0] for r in self.conn.execute(
            "SELECT source_native_id FROM source_records WHERE"
            " adapter LIKE 'geonames-staged:%'").fetchall()}
        self.assertEqual(ids_, {"1", "2", "3"})         # no FR, no lake

    def test_min_population_floor_only_for_populated_places(self):
        out = self._mat(feature_classes=["P", "H"], min_population=100)
        ids_ = {r[0] for r in self.conn.execute(
            "SELECT source_native_id FROM source_records WHERE"
            " adapter LIKE 'geonames-staged:%'").fetchall()}
        self.assertEqual(ids_, {"1", "2", "4"})   # hamlet out, lake kept
        self.assertEqual(out["records_in_region"], 3)

    def test_alt_name_selection_policy(self):
        self._mat()
        a = self._attrs("1")
        names = a["alt_names_v2"]
        got = {(e.get("lang"), e["name"]) for e in names}
        self.assertNotIn(("wkdt", "Q72"), got)
        self.assertNotIn(("link", "https://en.wikipedia.org/wiki/Z"), got)
        self.assertFalse(any(e["name"] == "8000" for e in names))
        self.assertIn((None, "ZRH"), got)                # iata untagged
        self.assertIn(("ja", "チューリッヒ"), got)
        de = [e for e in names if e.get("lang") == "de"]
        self.assertEqual(len(de), 3)                     # per-lang cap
        self.assertTrue(de[0].get("preferred"))          # preferred first
        self.assertEqual(a["alt_names_v2_total"], 7)     # pre-cap count
        self.assertEqual(a["alt_policy"], "geonames-staged/1.0")
        berne = self._attrs("2")["alt_names_v2"][0]
        self.assertEqual(berne["kind"], "historic")

    def test_feature_without_alt_names_has_no_alt_keys(self):
        self._mat()
        a = self._attrs("3")
        self.assertNotIn("alt_names_v2", a)
        self.assertNotIn("alt_names_v2_total", a)

    def test_without_alt_snapshot_still_materializes(self):
        out = self._mat(alt_snapshot=None)
        self.assertEqual(out["records_in_region"], 3)
        self.assertNotIn("alt_names_v2", self._attrs("1"))

    def test_idempotent_and_staging_untouched(self):
        before = self.conn.execute(
            "SELECT count(*), md5(string_agg(attributes::text, ''"
            " ORDER BY source_native_id)) FROM source_records WHERE"
            " adapter='geonames'").fetchone()
        first = self._mat()
        second = self._mat()
        self.assertEqual(first["records_accepted"], 3)
        self.assertEqual(second["records_accepted"], 0)
        self.assertEqual(second["records_in_region"], 3)
        after = self.conn.execute(
            "SELECT count(*), md5(string_agg(attributes::text, ''"
            " ORDER BY source_native_id)) FROM source_records WHERE"
            " adapter='geonames'").fetchone()
        self.assertEqual(before, after)

    def test_regions_have_disjoint_downstream_scopes(self):
        """Regression: regions share dataset+snapshot, so the adapter id
        must be region-specific — otherwise a workflow's scope query
        (dataset, snapshot, adapter, version) re-processes every other
        region's records."""
        ch = self._mat()
        fr = self.region.materialize_region(
            self.conn, dataset_id=DS, feature_snapshot=self.fsha,
            licence_domain="open", countries=["FR"],
            feature_classes=["P"], alt_snapshot=self.asha)
        self.assertNotEqual(ch["adapter"], fr["adapter"])

        def scope(o):
            return {r[0] for r in self.conn.execute(
                "SELECT source_native_id FROM source_records WHERE"
                " dataset_id=%s AND snapshot_sha256=%s AND adapter=%s AND"
                " adapter_version=%s",
                (DS, o["snapshot_sha256"], o["adapter"],
                 o["adapter_version"])).fetchall()}
        self.assertEqual(scope(ch), {"1", "2", "3"})
        self.assertEqual(scope(fr), {"5"})
        # same region definition -> same adapter id (idempotent identity)
        again = self._mat()
        self.assertEqual(again["adapter"], ch["adapter"])

    def test_provenance_binding(self):
        self._mat()
        row = self.conn.execute(
            "SELECT snapshot_sha256, licence_domain, record_locator,"
            " geometry_format FROM source_records WHERE"
            " adapter LIKE 'geonames-staged:%' AND source_native_id='1'"
        ).fetchone()
        self.assertEqual(row[0], self.fsha)
        self.assertEqual(row[1], "open")
        self.assertTrue(row[2].startswith("geonames-staged:"))
        self.assertEqual(row[3], "geojson")


@requires_pg
class MaterializeProvenanceAndLicenceTest(MaterializeRegionTest):
    """Review G1 findings: derived records must name the alt-name snapshot
    they were built from, a different alt snapshot must NOT be silently
    ignored, and alt names may not cross licence domains."""

    def test_record_names_its_alt_name_snapshot(self):
        self._mat()
        a = self._attrs("1")
        self.assertEqual(a["alt_snapshot"], self.asha)

    def test_different_alt_snapshot_is_a_different_scope_not_a_noop(self):
        first = self._mat()
        # a refreshed alt-names snapshot (different sha) for the same region
        import zipfile
        az2 = Path(self.tmp.name) / "alt2.zip"
        with zipfile.ZipFile(az2, "w") as z:
            z.writestr("alternateNamesV2.txt",
                       "\t".join(["900", "1", "de", "Zueri", "", "", "", "",
                                  "", ""]) + "\n")
        asha2 = hashlib.sha256(az2.read_bytes()).hexdigest()
        gb.stage_alt_names(self.conn, az2, dataset_id=DS,
                           snapshot_sha256=asha2, licence_domain="open")
        second = self._mat(alt_snapshot=asha2)
        self.assertNotEqual(first["adapter"], second["adapter"])
        self.assertEqual(second["records_accepted"], 3)     # not 0
        rows = self.conn.execute(
            "SELECT attributes->'alt_names_v2' FROM source_records WHERE"
            " adapter=%s AND source_native_id='1'",
            (second["adapter"],)).fetchone()[0]
        self.assertEqual([e["name"] for e in rows], ["Zueri"])

    def test_alt_names_from_another_licence_domain_are_not_attached(self):
        import zipfile
        az = Path(self.tmp.name) / "alt_restricted.zip"
        with zipfile.ZipFile(az, "w") as z:
            z.writestr("alternateNamesV2.txt", "\n".join(
                "\t".join([str(i), "1", "de", n, "", "", "", "", "", ""])
                for i, n in [(800, "Open1"), (801, "Restricted1")]) + "\n")
        sha = hashlib.sha256(az.read_bytes()).hexdigest()
        gb.stage_alt_names(self.conn, az, dataset_id=DS,
                           snapshot_sha256=sha, licence_domain="open")
        # relabel one row's domain as the staging tier would hold it for
        # a differently-licensed source (bypass the immutability trigger
        # of source_records only; source_alt_names is plain staging)
        self.conn.execute(
            "UPDATE source_alt_names SET licence_domain='restricted'"
            " WHERE alt_name_id=801")
        self.conn.commit()
        out = self._mat(alt_snapshot=sha)
        names = [e["name"] for e in self._attrs("1")["alt_names_v2"]]
        self.assertEqual(names, ["Open1"])
        self.assertEqual(out["alt_names_excluded_licence"], 1)
