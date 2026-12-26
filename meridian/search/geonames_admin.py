"""GeoNames administrative display names from published code tables.

GeoNames country dumps store ``admin1`` / ``admin2`` codes on features
and publish the corresponding names in ``admin1CodesASCII.txt`` and
``admin2Codes.txt``. This module never invents a name: a missing code,
an unloaded table, or a malformed row leaves the display name unset.

Canonical assertions are not rewritten. Search documents may fill a
blank ``admin1_name`` / ``admin2_name`` from these tables when the
operator points ``MERIDIAN_GEONAMES_ADMIN1_CODES`` /
``MERIDIAN_GEONAMES_ADMIN2_CODES`` at acquired files.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_admin1_codes_ascii(text: str) -> dict[str, dict]:
    """Parse GeoNames ``admin1CodesASCII.txt``.

    Columns: code, name, name ascii, geonameid. ``code`` is
    ``{country}.{admin1}``.
    """
    out: dict[str, dict] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        code = parts[0].strip()
        name = parts[1].strip()
        if not code or not name or "." not in code:
            continue
        ascii_name = parts[2].strip() if len(parts) > 2 else ""
        geoname_id = parts[3].strip() if len(parts) > 3 else ""
        out[code] = {
            "name": name,
            "ascii_name": ascii_name or None,
            "geoname_id": geoname_id or None,
        }
    return out


def parse_admin2_codes(text: str) -> dict[str, dict]:
    """Parse GeoNames ``admin2Codes.txt``.

    Columns: concatenated codes, name, ascii name, geonameId.
    Concatenated codes are ``{country}.{admin1}.{admin2}``.
    """
    out: dict[str, dict] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        code = parts[0].strip()
        name = parts[1].strip()
        if not code or not name or code.count(".") < 2:
            continue
        ascii_name = parts[2].strip() if len(parts) > 2 else ""
        geoname_id = parts[3].strip() if len(parts) > 3 else ""
        out[code] = {
            "name": name,
            "ascii_name": ascii_name or None,
            "geoname_id": geoname_id or None,
        }
    return out


def admin1_lookup_key(country_code: str | None, admin1_code: str | None
                      ) -> str | None:
    if not country_code or not admin1_code:
        return None
    country = str(country_code).strip().upper()
    code = str(admin1_code).strip()
    if not country or not code:
        return None
    if code.upper().startswith(country + "."):
        return code
    return f"{country}.{code}"


def admin2_lookup_key(country_code: str | None, admin1_code: str | None,
                      admin2_code: str | None) -> str | None:
    if not country_code or not admin1_code or not admin2_code:
        return None
    country = str(country_code).strip().upper()
    a1 = str(admin1_code).strip()
    a2 = str(admin2_code).strip()
    if not country or not a1 or not a2:
        return None
    if a2.upper().startswith(country + ".") and a2.count(".") >= 2:
        return a2
    if a1.upper().startswith(country + "."):
        return f"{a1}.{a2}"
    return f"{country}.{a1}.{a2}"


def apply_geonames_admin_names(doc: dict, lookups: dict) -> dict:
    """Fill blank admin display names from GeoNames code tables.

    Existing names stay unchanged. Missing lookup rows stay blank.
    """
    admin1 = lookups.get("admin1") or {}
    admin2 = lookups.get("admin2") or {}
    if not doc.get("admin1_name"):
        key = admin1_lookup_key(doc.get("country_code"),
                                doc.get("admin1_code"))
        row = admin1.get(key) if key else None
        if row and row.get("name"):
            doc["admin1_name"] = row["name"]
            doc["admin1_name_source"] = "geonames.admin1CodesASCII"
    if not doc.get("admin2_name"):
        key = admin2_lookup_key(
            doc.get("country_code"), doc.get("admin1_code"),
            doc.get("admin2_code"))
        row = admin2.get(key) if key else None
        if row and row.get("name"):
            doc["admin2_name"] = row["name"]
            doc["admin2_name_source"] = "geonames.admin2Codes"
    return doc


def _read_table(path: str | None, parser) -> tuple[dict, dict | None]:
    if not path:
        return {}, None
    p = Path(path)
    if not p.is_file():
        return {}, {
            "path": str(p),
            "loaded": False,
            "reason": "file_missing",
        }
    data = p.read_bytes()
    text = data.decode("utf-8")
    table = parser(text)
    return table, {
        "path": str(p),
        "loaded": True,
        "sha256": _sha256_bytes(data),
        "rows": len(table),
        "bytes": len(data),
    }


def load_lookups_from_env() -> tuple[dict, dict]:
    """Load optional operator-supplied GeoNames admin code tables.

    Returns ``(lookups, evidence)``. Empty lookups mean no enrichment.
    """
    admin1, ev1 = _read_table(
        os.environ.get("MERIDIAN_GEONAMES_ADMIN1_CODES"),
        parse_admin1_codes_ascii)
    admin2, ev2 = _read_table(
        os.environ.get("MERIDIAN_GEONAMES_ADMIN2_CODES"),
        parse_admin2_codes)
    lookups = {"admin1": admin1, "admin2": admin2}
    evidence = {
        "admin1": ev1,
        "admin2": ev2,
        "source": "geonames.org dump code tables",
    }
    return lookups, evidence
