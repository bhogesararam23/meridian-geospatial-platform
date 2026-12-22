"""GeoNames dump importer (GEO-0007 / M5, Workstream C).

Streams GeoNames tab-delimited dumps — never loads the full file into
memory. Accepts:

- a .zip containing dump members (per-country ``XX.txt`` or
  ``allCountries.txt``), or
- raw tab-delimited bytes of a single dump file.

Optional ``alt_names_path``: filesystem path to an ``alternateNamesV2``
.zip (or .txt) archived blob — streamed and filtered to the geonameids
seen in the primary file, producing language-tagged variants.

GeoNames TSV columns (allCountries / per-country files):
geonameid, name, asciiname, alternatenames, latitude, longitude,
feature_class, feature_code, country_code, cc2, admin1..admin4,
population, elevation, dem, timezone, modification_date.

NOTE the column order: latitude BEFORE longitude. We emit GeoJSON
``Point [lon, lat]`` and declare ``axis_order='lon_lat'``.

alternateNamesV2 columns:
alternateNameId, geonameid, isolanguage, alternate_name,
isPreferredName, isShortName, isColloquialName, isHistoricName,
from, to.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from .adapters import ExtractedRecord

ADAPTER_VERSION = "1.0"

_MAX_MEMBER_UNCOMPRESSED = 2 * 1024 ** 3  # 2 GiB safety cap

_COLS = ["geonameid", "name", "asciiname", "alternatenames", "latitude",
         "longitude", "feature_class", "feature_code", "country_code",
         "cc2", "admin1", "admin2", "admin3", "admin4", "population",
         "elevation", "dem", "timezone", "modification_date"]

_ALT_COLS = ["alternateNameId", "geonameid", "isolanguage",
             "alternate_name", "isPreferredName", "isShortName",
             "isColloquialName", "isHistoricName", "from", "to"]

# GeoNames isolanguage codes that are NOT real languages
_NONLANG = {"post", "iata", "icao", "faac", "abbr"}


def _open_member(data: bytes, member: str | None):
    """Return a binary file-like for the dump member."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return io.BytesIO(data)      # raw TSV bytes
    names = zf.namelist()
    if member:
        cand = [n for n in names
                if member.lower() in n.lower()
                and "readme" not in n.lower()]
        if not cand:
            raise ValueError(f"member {member!r} not in zip "
                             f"({names[:5]}...)")
        name = max(cand, key=lambda n: zf.getinfo(n).file_size)
    else:
        # GeoNames zips ship readme.txt alongside the dump — never pick
        # documentation as data. Prefer the largest remaining .txt.
        cands = [n for n in names
                 if n.lower().endswith(".txt")
                 and "alternatenames" not in n.lower()
                 and "readme" not in n.lower()]
        if not cands:
            raise ValueError("no dump .txt member in zip")
        name = max(cands, key=lambda n: zf.getinfo(n).file_size)
    info = zf.getinfo(name)
    if info.file_size > _MAX_MEMBER_UNCOMPRESSED:
        raise ValueError("member exceeds uncompressed cap")
    return zf.open(name)


def _open_member_path(path: Path, member: str):
    """Streaming variant of _open_member for on-disk archives — the
    alternateNamesV2 dump is ~1 GiB uncompressed and must never be
    fully buffered."""
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return open(path, "rb")
    names = zf.namelist()
    cand = [n for n in names
            if member.lower() in n.lower()
            and "readme" not in n.lower()]
    if not cand:
        raise ValueError(f"member {member!r} not in zip ({names[:5]}...)")
    # largest match wins (readme decoys excluded above)
    name = max(cand, key=lambda n: zf.getinfo(n).file_size)
    info = zf.getinfo(name)
    if info.file_size > _MAX_MEMBER_UNCOMPRESSED:
        raise ValueError("member exceeds uncompressed cap")
    return zf.open(name)


def _rows(fh):
    for raw in fh:
        line = raw.decode("utf-8", errors="replace").rstrip("\n\r")
        if line:
            yield line.split("\t")


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _i(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _parse_alternatenames(field: str) -> list[str]:
    """allCountries 'alternatenames' column: comma-separated names.
    Source-provided variants — preserved verbatim."""
    if not field:
        return []
    return [a for a in field.split(",") if a]


def feature_attributes(d: dict, cc: str) -> dict:
    """Map one GeoNames feature row (column-name dict) to the staged
    attribute dict. Shared by the in-memory adapter and the bulk loader
    so both produce byte-identical staging attributes."""
    return {
        "geoname_id": d["geonameid"].strip(),
        "name": d["name"].strip(),
        "ascii_name": d["asciiname"].strip() or None,
        "feature_class": d["feature_class"].strip(),
        "feature_code": d["feature_code"].strip(),
        "country_code": cc or None,
        "admin1_code": d["admin1"].strip() or None,
        "admin2_code": d["admin2"].strip() or None,
        "admin3_code": d["admin3"].strip() or None,
        "admin4_code": d["admin4"].strip() or None,
        "population": _i(d["population"]),
        "elevation": _i(d["elevation"]),
        "timezone": d["timezone"].strip() or None,
        "modification_date": d["modification_date"].strip() or None,
    }


def extract_geonames(data: bytes, *, member: str | None = None,
                     alt_names_path: str | None = None,
                     country_filter: list[str] | None = None,
                     feature_classes: list[str] | None = None,
                     min_population: int | None = None,
                     max_records: int | None = None,
                     ) -> tuple[list, list[str]]:
    """Extract GeoNames features -> ExtractedRecords.

    alt_names_path: optional path to alternateNamesV2 dump (zip or
    txt). Two-pass: primary ids collected first, alt file streamed
    once and filtered.
    """
    records: list[ExtractedRecord] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()

    fh = _open_member(data, member)
    n = 0
    for cols in _rows(fh):
        if len(cols) < 19:
            warnings.append(f"row {n}: {len(cols)} cols < 19 — skipped")
            n += 1
            continue
        d = dict(zip(_COLS, cols, strict=False))
        gid = d["geonameid"].strip()
        if not gid:
            n += 1
            continue
        cc = d["country_code"].strip().upper()
        if country_filter and cc not in {c.upper() for c in
                                         country_filter}:
            n += 1
            continue
        if feature_classes and d["feature_class"].strip().upper() \
                not in {c.upper() for c in feature_classes}:
            n += 1
            continue
        if max_records is not None and len(records) >= max_records:
            warnings.append(f"max_records {max_records} reached — "
                            "input truncated by request")
            break
        # population floor applies only to populated places: admin and
        # natural features legitimately carry no population and are kept
        if min_population is not None and d["feature_class"].strip() \
                .upper() == "P":
            pop = _i(d["population"])
            if pop is not None and pop < min_population:
                n += 1
                continue
        lat, lon = _f(d["latitude"]), _f(d["longitude"])
        if lat is None or lon is None or not (-90 <= lat <= 90 and
                                              -180 <= lon <= 180):
            warnings.append(f"geonameid {gid}: bad coordinates — skipped")
            n += 1
            continue
        attrs = feature_attributes(d, cc)
        alts = _parse_alternatenames(d["alternatenames"])
        if alts:
            attrs["alt_names"] = alts
        records.append(ExtractedRecord(
            source_native_id=gid,
            attributes={k: v for k, v in attrs.items() if v is not None},
            geometry={
                "payload": {"type": "Point",
                            "coordinates": [lon, lat]},
                "payload_format": "geojson",
                "source_crs": "OGC:CRS84",
                "axis_order": "lon_lat",
                "height_type": "unknown",
            },
            record_locator=f"geonames:{member or 'dump'}:{gid}",
        ))
        seen_ids.add(gid)
        n += 1

    # ---- optional alternateNamesV2 merge (language-tagged) ----
    if alt_names_path:
        merged = _merge_alt_names_v2(alt_names_path, seen_ids,
                                     records, warnings)
        warnings.extend(merged)

    return records, warnings


def _merge_alt_names_v2(path: str, ids: set[str],
                        records: list[ExtractedRecord],
                        warnings: list[str]) -> list[str]:
    """Stream alternateNamesV2, attach language-tagged variants to the
    matching records' alt_names_v2 attribute. Bounded memory: one pass,
    per-record lists only."""
    p = Path(path)
    if not p.is_file():
        return [f"alt_names_path {path} not found — skipped"]
    try:
        fh = _open_member_path(p, "alternateNamesV2")
    except Exception as exc:
        return [f"alt names open failed: {exc}"]
    by_id = {r.source_native_id: r for r in records}
    added = 0
    for _i, cols in enumerate(_rows(fh)):
        if len(cols) < 8:
            continue
        d = dict(zip(_ALT_COLS, cols, strict=False))
        gid = d["geonameid"].strip()
        if gid not in ids:
            continue
        rec = by_id.get(gid)
        if rec is None:
            continue
        alt = d["alternate_name"].strip()
        if not alt:
            continue
        lang = d["isolanguage"].strip()
        entry = {"name": alt}
        if lang and lang not in _NONLANG:
            entry["lang"] = lang
        if d["isPreferredName"].strip() in ("1", "true", "True"):
            entry["preferred"] = True
        if d["isShortName"].strip() in ("1", "true", "True"):
            entry["short"] = True
        if d["isColloquialName"].strip() in ("1", "true", "True"):
            entry["colloquial"] = True
        if d["isHistoricName"].strip() in ("1", "true", "True"):
            entry["kind"] = "historic"
        rec.attributes.setdefault("alt_names_v2", []).append(entry)
        added += 1
    if added:
        warnings.append(f"alternateNamesV2: attached {added} variants")
    return warnings
