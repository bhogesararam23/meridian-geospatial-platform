#!/usr/bin/env python3
"""Meridian source-registry validator and summary tool.

Validates source-manifests/providers/*.json and source-manifests/datasets/*.json
against the structural requirements of the dataset-card/provider model and the
fail-closed licensing/lifecycle rules of docs/data/SOURCE_INTELLIGENCE_MODEL.md
and DATA_AND_LICENSING_POLICY.md.

Deliberately stdlib-only and offline: CI must not depend on external sites.
JSON Schema documents the contract; this script enforces it plus the semantic
rules JSON Schema cannot express (licence verification vs admission status,
evidence requirements, cross-record references).

Usage:
    python scripts/registry_check.py            # validate + summary
    python scripts/registry_check.py --summary  # summary only (still validates)
    python scripts/registry_check.py --json     # machine-readable report

Exit 0 = pass, 1 = validation errors, 2 = usage/IO error.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
PROVIDERS_DIR = ROOT / "source-manifests" / "providers"
DATASETS_DIR = ROOT / "source-manifests" / "datasets"
SCHEMA_DIR = ROOT / "source-manifests" / "schema"

_FORMAT_CHECKER = FormatChecker()


def _load_schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def schema_errors(rec: dict, schema_name: str) -> list[str]:
    """Validate a record against its JSON Schema (Draft 2020-12) with format checks.

    Only local $refs exist in our schemas; jsonschema resolves internal refs
    without any network access.
    """
    schema = _load_schema(schema_name)
    validator = Draft202012Validator(schema, format_checker=_FORMAT_CHECKER)
    out = []
    for e in sorted(validator.iter_errors(rec), key=lambda x: list(x.absolute_path)):
        ptr = "/" + "/".join(str(p) for p in e.absolute_path) if e.absolute_path else "/"
        out.append(f"schema: {ptr}: {e.message}")
    return out

SCHEMA_VERSION = "1.0"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,127}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URI_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s]+(?:/\S*)?$")

EVALUATION_STATUSES = {"discovered", "under_evaluation", "rule_admitted", "verified", "rejected"}
ADMISSION_STATUSES = {"candidate", "accepted", "accepted_with_restrictions",
                      "quarantined", "rejected", "deprecated"}
ACQUISITION_ELIGIBLE = {"accepted", "accepted_with_restrictions"}
# Must stay in sync with meridian/acquire/policy.py ELIGIBLE_DOMAINS.
ACQUISITION_DOMAINS = {"open", "sharealike"}
LICENCE_DOMAINS = {"open", "sharealike", "osm", "restricted", "original", "unclassified"}
LICENCE_VERIFY = {"verified", "unverified", "conflicting", "unknown"}
PERMISSION_VALUES = {"yes", "no", "conditional", "unknown"}
EVIDENCE_RESULTS = {"ok", "failed", "unclear"}
CATEGORIES = {"boundaries", "administrative", "places", "addresses", "buildings",
              "transportation", "hydrography", "elevation", "landcover", "imagery",
              "remote_sensing", "climate", "humanitarian", "infrastructure",
              "tourism", "cultural", "other"}
PROVIDER_KINDS = {"government_national", "government_state", "government_local",
                  "intergovernmental", "academic", "community", "independent",
                  "commercial", "platform"}
DB_RIGHTS = {"none_identified", "sui_generis_considered", "sui_generis_asserted", "unknown"}

errors: list[str] = []
warnings: list[str] = []


def err(ctx: str, msg: str) -> None:
    errors.append(f"{ctx}: {msg}")


def warn(ctx: str, msg: str) -> None:
    warnings.append(f"{ctx}: {msg}")


def is_obj(v) -> bool:
    return isinstance(v, dict)


def is_str(v) -> bool:
    return isinstance(v, str)


def check_date(ctx: str, field: str, value) -> None:
    if value is None:
        return
    if not is_str(value) or not DATE_RE.match(value):
        err(ctx, f"{field} must be ISO date YYYY-MM-DD or null, got {value!r}")
        return
    try:
        date.fromisoformat(value)
    except ValueError:
        err(ctx, f"{field} is not a real calendar date: {value!r}")


def check_uri(ctx: str, field: str, value, required: bool = False) -> None:
    if value is None:
        if required:
            err(ctx, f"{field} is required")
        return
    if not is_str(value) or not URI_RE.match(value):
        err(ctx, f"{field} must be an absolute URI, got {value!r}")


def check_evidence_list(ctx: str, ev) -> None:
    if not isinstance(ev, list) or not ev:
        err(ctx, "evidence must be a non-empty array")
        return
    for i, e in enumerate(ev):
        c = f"{ctx}.evidence[{i}]"
        if not is_obj(e):
            err(c, "evidence entry must be an object")
            continue
        for k in ("url", "supports", "checked_at", "result"):
            if k not in e:
                err(c, f"missing required field '{k}'")
        check_uri(c, "url", e.get("url"), required=True)
        check_date(c, "checked_at", e.get("checked_at"))
        sup = e.get("supports")
        if "supports" in e and not (is_str(sup) or (isinstance(sup, list) and sup and all(is_str(x) for x in sup))):
            err(c, "supports must be a string or non-empty string array")
        if "result" in e and (not is_str(e["result"]) or e["result"] not in EVIDENCE_RESULTS):
            err(c, f"result must be one of {sorted(EVIDENCE_RESULTS)}")


def _review_date(rec: dict) -> str | None:
    if is_str(rec.get("last_reviewed")):
        return rec["last_reviewed"]
    quality = rec.get("quality")
    if is_obj(quality) and is_str(quality.get("last_verified")):
        return quality["last_verified"]
    dates = rec.get("dates")
    if is_obj(dates) and is_str(dates.get("licence_evaluated")):
        return dates["licence_evaluated"]
    return None


def verified_licence_evidence(rec: dict) -> bool:
    """True when verified status is backed by hashed, dated licence evidence."""
    review = _review_date(rec)
    for e in rec.get("evidence") or []:
        if not is_obj(e):
            continue
        sha = e.get("sha256")
        checked = e.get("checked_at")
        if e.get("result") != "ok" or not is_str(sha) or len(sha) != 64:
            continue
        if not is_str(checked):
            continue
        if review and checked > review:
            continue
        return True
    return False


def evidence_supports(ev_list, claim: str) -> bool:
    for e in ev_list or []:
        if not is_obj(e):
            continue
        sup = e.get("supports")
        if e.get("result") == "ok" and (sup == claim or (isinstance(sup, list) and claim in sup)):
            return True
    return False


def check_licence_block(ctx: str, lic, top: bool = True) -> None:
    """Structural + verification checks for a licence block (top-level or override)."""
    if not is_obj(lic):
        err(ctx, "licence must be an object")
        return
    for k in ("name", "scope", "verification"):
        if k not in lic:
            err(ctx, f"licence missing required field '{k}'")
    if "name" in lic and not is_str(lic["name"]):
        err(ctx, "licence.name must be a string")
    scope = lic.get("scope")
    allowed = {"provider", "dataset", "release", "theme", "layer", "asset", "mixed"} if top else {"dataset", "release", "theme", "layer", "asset"}
    if scope is not None and (not is_str(scope) or scope not in allowed):
        err(ctx, f"licence.scope {scope!r} not in {sorted(allowed)}")
    for f in ("licence_url", "terms_url"):
        if f in lic:
            check_uri(ctx, f"licence.{f}", lic[f])
    perms = lic.get("permissions")
    if perms is not None:
        if not is_obj(perms):
            err(ctx, "licence.permissions must be an object")
        else:
            for pk, pv in perms.items():
                if pk not in {"redistribution", "modification", "commercial_use", "share_alike"}:
                    err(ctx, f"licence.permissions has unknown key {pk!r}")
                elif not is_str(pv) or pv not in PERMISSION_VALUES:
                    err(ctx, f"licence.permissions.{pk} must be one of {sorted(PERMISSION_VALUES)}")
    if "database_rights" in lic and (not is_str(lic["database_rights"])
                                     or lic["database_rights"] not in DB_RIGHTS):
        err(ctx, f"licence.database_rights must be one of {sorted(DB_RIGHTS)}")
    ver = lic.get("verification")
    if is_obj(ver):
        vs = ver.get("status")
        if vs is not None and (not is_str(vs) or vs not in LICENCE_VERIFY):
            err(ctx, f"licence.verification.status must be one of {sorted(LICENCE_VERIFY)}")
        check_date(ctx, "licence.verification.evaluated_at", ver.get("evaluated_at"))
    elif "verification" in lic:
        err(ctx, "licence.verification must be an object")
    if "restrictions" in lic and not isinstance(lic["restrictions"], list):
        err(ctx, "licence.restrictions must be an array")


def validate_dataset(path: Path, provider_ids: set[str]) -> dict | None:
    ctx = f"dataset:{path.stem}"
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as ex:
        err(ctx, f"invalid JSON: {ex}")
        return None
    if not is_obj(rec):
        err(ctx, "record must be a JSON object")
        return None

    for se in schema_errors(rec, "dataset-card.schema.json"):
        err(ctx, se)

    for k in ("schema_version", "dataset_id", "provider_id", "title", "category",
              "evaluation_status", "admission_status", "licence_domain",
              "coverage", "access", "licence", "evidence"):
        if k not in rec:
            err(ctx, f"missing required field '{k}'")

    if rec.get("schema_version") != SCHEMA_VERSION:
        err(ctx, f"schema_version must be '{SCHEMA_VERSION}', got {rec.get('schema_version')!r}")

    did = rec.get("dataset_id")
    if did is not None and (not is_str(did) or not ID_RE.match(did)):
        err(ctx, f"dataset_id {did!r} must match {ID_RE.pattern}")
    elif did != path.stem:
        err(ctx, f"dataset_id '{did}' does not match filename '{path.stem}'")

    pid = rec.get("provider_id")
    if pid is not None:
        if not is_str(pid) or not ID_RE.match(pid):
            err(ctx, f"provider_id {pid!r} invalid")
        elif pid not in provider_ids:
            err(ctx, f"provider_id '{pid}' has no providers/{pid}.json record")

    cat = rec.get("category")
    if cat is not None and (not is_str(cat) or cat not in CATEGORIES):
        err(ctx, f"category {cat!r} not in controlled vocabulary")

    es, ads = rec.get("evaluation_status"), rec.get("admission_status")
    if es is not None and (not is_str(es) or es not in EVALUATION_STATUSES):
        err(ctx, f"evaluation_status {es!r} not in {sorted(EVALUATION_STATUSES)}")
    if ads is not None and (not is_str(ads) or ads not in ADMISSION_STATUSES):
        err(ctx, f"admission_status {ads!r} not in {sorted(ADMISSION_STATUSES)}")

    # --- fail-closed lifecycle/licensing rules ---
    lic = rec.get("licence")
    lic_verify_status = None
    if is_obj(lic):
        ver = lic.get("verification")
        if is_obj(ver):
            lic_verify_status = ver.get("status")
        check_licence_block(ctx, lic, top=True)
        for i, ov in enumerate(lic.get("licence_overrides") or []):
            oc = f"{ctx}.licence.licence_overrides[{i}]"
            if not is_obj(ov) or "applies_to" not in ov or "licence" not in ov:
                err(oc, "override requires 'applies_to' and 'licence'")
                continue
            check_licence_block(oc, ov["licence"], top=False)
            ovlic = ov.get("licence")
            ovver = ovlic.get("verification") if is_obj(ovlic) else None
            ov_status = ovver.get("status") if is_obj(ovver) else None
            if (ov_status == "conflicting"
                    and ads not in {"quarantined", "rejected", "deprecated"}):
                err(oc, "conflicting licence override requires admission_status 'quarantined'")
    else:
        err(ctx, "licence block missing or not an object")

    domain = rec.get("licence_domain")
    if domain is not None and (not is_str(domain) or domain not in LICENCE_DOMAINS):
        err(ctx, f"licence_domain {domain!r} not in {sorted(LICENCE_DOMAINS)}")

    ads_eligible = isinstance(ads, str) and ads in ACQUISITION_ELIGIBLE
    domain_eligible = isinstance(domain, str) and domain in ACQUISITION_DOMAINS

    eval_only = rec.get("evaluation_only", False)
    if eval_only and ads_eligible:
        err(ctx, "evaluation_only dataset cannot be acquisition-eligible (OSM isolation, ADR-0008)")
    if domain == "osm" and not eval_only:
        err(ctx, "licence_domain 'osm' requires evaluation_only=true "
                 "(ADR-0008 isolation)")
    if not domain_eligible and ads_eligible:
        err(ctx, f"licence_domain '{domain}' cannot be acquisition-eligible "
                 f"(only {sorted(ACQUISITION_DOMAINS)} may be)")

    if ads_eligible:
        if lic_verify_status != "verified":
            err(ctx, f"admission '{ads}' requires licence.verification.status='verified' (got {lic_verify_status!r})")
        if not evidence_supports(rec.get("evidence"), "licence"):
            err(ctx, f"admission '{ads}' requires ≥1 evidence entry with result 'ok' supporting 'licence'")
        if lic_verify_status == "verified" and not verified_licence_evidence(rec):
            err(ctx, "licence.verification.status='verified' requires ≥1 evidence "
                     "entry with result 'ok', a 64-char sha256, and checked_at "
                     "not later than the card review date")
        if ads == "accepted_with_restrictions":
            restr = lic.get("restrictions") if is_obj(lic) else None
            ov_restr = any(
                is_obj(ov.get("licence")) and ov["licence"].get("restrictions")
                for ov in (lic.get("licence_overrides") or []) if is_obj(lic)
            )
            if not (restr or ov_restr):
                err(ctx, "accepted_with_restrictions requires non-empty licence.restrictions[]")

    # --- coverage ---
    cov = rec.get("coverage")
    if is_obj(cov):
        ct = cov.get("type")
        if ct is not None and (not is_str(ct)
                               or ct not in {"global", "countries", "region", "local", "unknown"}):
            err(ctx, f"coverage.type {ct!r} invalid")
        if ct == "unknown" and ads_eligible:
            warn(ctx, "acquisition-eligible record has coverage.type 'unknown'")
        ext = cov.get("extent")
        if ext is not None:
            if not is_obj(ext):
                err(ctx, "coverage.extent must be an object")
            else:
                for k in ("west", "south", "east", "north"):
                    v = ext.get(k)
                    if not isinstance(v, (int, float)) or isinstance(v, bool):
                        err(ctx, f"coverage.extent.{k} must be a number")
                if all(isinstance(ext.get(k), (int, float)) and not isinstance(ext.get(k), bool) for k in ("west", "south", "east", "north")):
                    if not (-180 <= ext["west"] <= 180 and -180 <= ext["east"] <= 180):
                        err(ctx, "coverage.extent west/east out of range")
                    if not (-90 <= ext["south"] <= 90 and -90 <= ext["north"] <= 90):
                        err(ctx, "coverage.extent south/north out of range")
                    if ext["south"] > ext["north"]:
                        err(ctx, "coverage.extent south must be <= north")
    elif "coverage" in rec:
        err(ctx, "coverage must be an object")

    # --- access ---
    acc = rec.get("access")
    if is_obj(acc):
        check_uri(ctx, "access.landing_page", acc.get("landing_page"), required=True)
        check_uri(ctx, "access.api_endpoint", acc.get("api_endpoint"))
        if ("availability" in acc and (not is_str(acc["availability"])
                or acc["availability"] not in {"available", "restricted", "discontinued", "unknown"})):
            err(ctx, f"access.availability {acc['availability']!r} invalid")
        for i, d in enumerate(acc.get("download_urls") or []):
            dc = f"{ctx}.access.download_urls[{i}]"
            if not is_obj(d):
                err(dc, "must be object")
                continue
            check_uri(dc, "url", d.get("url"), required=True)
            if "format" not in d:
                err(dc, "missing 'format'")
    elif "access" in rec:
        err(ctx, "access must be an object")

    # --- dates ---
    dates = rec.get("dates")
    if is_obj(dates):
        for k in ("published", "last_updated", "discovered", "licence_evaluated"):
            if k in dates:
                check_date(ctx, f"dates.{k}", dates[k])

    check_evidence_list(ctx, rec.get("evidence"))
    if rec.get("evaluation_status") == "verified" and not verified_licence_evidence(rec):
        err(ctx, "evaluation_status='verified' requires ≥1 evidence entry with "
                 "result 'ok', a 64-char sha256, and checked_at not later than "
                 "the card review date")
    return rec


def validate_provider(path: Path) -> str | None:
    ctx = f"provider:{path.stem}"
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as ex:
        err(ctx, f"invalid JSON: {ex}")
        return None
    if not is_obj(rec):
        err(ctx, "record must be a JSON object")
        return None
    for se in schema_errors(rec, "source-provider.schema.json"):
        err(ctx, se)
    for k in ("schema_version", "provider_id", "name", "kind", "evidence"):
        if k not in rec:
            err(ctx, f"missing required field '{k}'")
    if rec.get("schema_version") != SCHEMA_VERSION:
        err(ctx, f"schema_version must be '{SCHEMA_VERSION}'")
    pid = rec.get("provider_id")
    if pid is not None:
        if not is_str(pid) or not ID_RE.match(pid):
            err(ctx, f"provider_id {pid!r} invalid")
        elif pid != path.stem:
            err(ctx, f"provider_id '{pid}' does not match filename '{path.stem}'")
    check_uri(ctx, "homepage", rec.get("homepage"))
    if "kind" in rec and (not is_str(rec["kind"]) or rec["kind"] not in PROVIDER_KINDS):
        err(ctx, f"kind {rec['kind']!r} not in {sorted(PROVIDER_KINDS)}")
    check_evidence_list(ctx, rec.get("evidence"))
    return pid if is_str(pid) else None


def load_json_dir(d: Path, kind: str) -> tuple[list, dict]:
    records = []
    seen = {}
    if not d.exists():
        return records, seen
    for p in sorted(d.glob("*.json")):
        rec = json.loads(p.read_text(encoding="utf-8")) if p.suffix == ".json" else None
        records.append((p, rec))
    return records, seen


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate Meridian source registry.")
    ap.add_argument("--json", action="store_true", help="emit JSON report")
    ap.add_argument("--quiet", action="store_true", help="suppress warnings")
    args = ap.parse_args()

    provider_ids: set[str] = set()
    providers = []
    datasets = []

    if PROVIDERS_DIR.exists():
        for p in sorted(PROVIDERS_DIR.glob("*.json")):
            pid = validate_provider(p)
            if pid:
                if pid in provider_ids:
                    err(f"provider:{pid}", "duplicate provider_id")
                provider_ids.add(pid)
                providers.append(pid)
    else:
        warn("registry", f"no providers directory at {PROVIDERS_DIR}")

    if DATASETS_DIR.exists():
        seen_ds: set[str] = set()
        for p in sorted(DATASETS_DIR.glob("*.json")):
            rec = validate_dataset(p, provider_ids)
            if rec and rec.get("dataset_id"):
                did = rec["dataset_id"]
                if did in seen_ds:
                    err(f"dataset:{did}", "duplicate dataset_id")
                seen_ds.add(did)
                datasets.append(rec)
    else:
        warn("registry", f"no datasets directory at {DATASETS_DIR}")

    # summary
    by_admission: dict[str, int] = {}
    by_domain: dict[str, int] = {}
    eligible = []
    for d in datasets:
        ads = d.get("admission_status", "?")
        by_admission[ads] = by_admission.get(ads, 0) + 1
        dom = d.get("licence_domain", "?")
        by_domain[dom] = by_domain.get(dom, 0) + 1
        d.get("access") or {}
        if (ads in ACQUISITION_ELIGIBLE and not d.get("evaluation_only")
                and d.get("licence_domain") in ACQUISITION_DOMAINS):
            eligible.append(d.get("dataset_id"))

    if args.json:
        print(json.dumps({
            "errors": errors, "warnings": warnings,
            "providers": len(providers), "datasets": len(datasets),
            "by_admission": by_admission, "by_domain": by_domain,
            "acquisition_eligible": eligible,
        }, indent=2))
    else:
        for w in warnings:
            print(f"WARN  {w}")
        for e in errors:
            print(f"FAIL  {e}")
        print(f"\nRegistry: {len(providers)} provider(s), {len(datasets)} dataset(s)")
        print(f"  admission: {by_admission}")
        print(f"  domains:   {by_domain}")
        print(f"  acquisition-eligible: {len(eligible)}")
        print(f"{len(errors)} error(s), {len(warnings)} warning(s)")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
