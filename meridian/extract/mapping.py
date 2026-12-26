"""Versioned schema mapping (M3/GEO-0005).

Converts extracted SourceRecords into canonical proposal payloads —
never writes canonical tables directly. A mapping spec is a versioned
JSON document:

{
  "mapping_version": "1.0",
  "entity_class": "city",
  "attributes": {
    "name": "name",                          # src field -> attribute key
    "population": {"field": "pop", "type": "integer"}
  },
  "drop_fields": ["internal_id"],
  "geometry": {"required": false},
  "external_ids": [{"namespace": "geonames", "field": "geonameid"}],
  "licence_domain": "open"                   # optional override; default
                                             # uses source_record domain
}

Every output proposal carries mapping_version in agent_version and a
deterministic idempotency key, so re-mapping is idempotent.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

MAPPING_SCHEMA_VERSION = "1.0"

_TYPES = {"string", "integer", "number", "boolean", "date", "json"}


def load_mapping(spec: dict | str) -> dict:
    """Validate + normalize a mapping spec (dict or JSON string)."""
    m = json.loads(spec) if isinstance(spec, str) else dict(spec)
    if m.get("mapping_version") != MAPPING_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported mapping_version {m.get('mapping_version')!r}; "
            f"expected {MAPPING_SCHEMA_VERSION!r}")
    if not m.get("entity_class"):
        raise ValueError("mapping requires entity_class")
    attrs = m.get("attributes") or {}
    for k, v in attrs.items():
        if isinstance(v, dict):
            t = v.get("type", "string")
            if t not in _TYPES:
                raise ValueError(f"attribute {k!r}: unknown type {t!r}")
            if "field" not in v:
                raise ValueError(f"attribute {k!r}: dict form requires 'field'")
    constants = m.get("constants")
    if constants is not None:
        if not isinstance(constants, dict):
            raise ValueError("constants must be an object of attribute values")
        for k, v in constants.items():
            if not isinstance(k, str) or not k:
                raise ValueError("constants keys must be non-empty strings")
            if isinstance(v, (dict, list)):
                raise ValueError(
                    f"constant {k!r}: nested values are not supported")
    return m


def _convert(value: Any, type_: str):
    """Return (converted, warning_or_None)."""
    if value is None:
        return None, None
    try:
        if type_ == "string":
            return str(value), None
        if type_ == "integer":
            if isinstance(value, bool):
                raise ValueError("bool is not integer")
            return int(value), None
        if type_ == "number":
            return float(value), None
        if type_ == "boolean":
            if isinstance(value, bool):
                return value, None
            if str(value).lower() in ("true", "false", "1", "0", "yes", "no"):
                return str(value).lower() in ("true", "1", "yes"), None
            raise ValueError(f"cannot interpret {value!r} as boolean")
        if type_ == "date":
            from datetime import date
            return date.fromisoformat(str(value)[:10]).isoformat(), None
        if type_ == "json":
            import json as _json
            v = _json.loads(value) if isinstance(value, str) else value
            if not isinstance(v, (list, dict)):
                raise ValueError("json type requires array or object")
            return v, None
    except Exception as exc:  # noqa: BLE001
        return None, f"type {type_} conversion failed for {value!r}: {exc}"
    return value, None


def apply_mapping(record: dict, mapping: dict) -> dict:
    """Map one source_record row (dict with source_record_id,
    source_native_id, attributes, geometry_*, licence_domain) to proposal
    payloads. Returns {proposals: [...], warnings: [...], rejected: {...}}.

    record['attributes'] is the extracted attribute dict;
    record['geometry'] is {payload, payload_format, source_crs,
    axis_order, height_type} or None.
    """
    warnings: list[str] = []
    rejected: dict[str, str] = {}
    attrs_in = record.get("attributes") or {}
    drop = set(mapping.get("drop_fields") or [])

    # --- attributes ---
    out_attrs: dict[str, Any] = {}
    attr_spec = mapping.get("attributes") or {}
    for target, spec in attr_spec.items():
        if isinstance(spec, str):
            src_field, type_ = spec, "string"
        else:
            src_field, type_ = spec["field"], spec.get("type", "string")
        if src_field in drop:
            continue
        if src_field not in attrs_in or attrs_in.get(src_field) in (None, ""):
            continue
        val, warn = _convert(attrs_in[src_field], type_)
        if warn:
            warnings.append(f"attr {target!r}: {warn}")
            rejected[target] = warn
            continue
        out_attrs[target] = val

    # Operator-declared constants (e.g. ISO country for a national
    # register). Source attributes win; constants never overwrite a
    # mapped source field.
    for key, value in (mapping.get("constants") or {}).items():
        if key in out_attrs or value in (None, ""):
            continue
        out_attrs[key] = value

    # --- geometry ---
    geom = record.get("geometry")
    geom_required = bool((mapping.get("geometry") or {}).get("required"))
    if geom_required and not geom:
        raise ValueError("mapping requires geometry but record has none")

    # --- external ids ---
    ext_ids = []
    for e in mapping.get("external_ids") or []:
        field = e.get("field")
        ns = e.get("namespace")
        if not field or not ns:
            warnings.append("external_ids entry missing field/namespace")
            continue
        val = attrs_in.get(field)
        if val in (None, ""):
            continue
        ext_ids.append({"namespace": ns, "external_id": str(val)})

    return {
        "entity_class": mapping["entity_class"],
        "attributes": out_attrs,
        "geometry": geom,
        "external_ids": ext_ids,
        "warnings": warnings,
        "rejected": rejected,
    }


def proposals_for_record(record: dict, mapped: dict,
                         mapping: dict) -> list[dict]:
    """Build proposal specs (not yet submitted) for one source record.

    Each spec: {proposal_type, payload, licence_domains, idempotency_key,
    agent_version}. entity_create carries source_record_id so provenance
    links to the exact staged record.
    """
    srid = record["source_record_id"]
    mver = mapping["mapping_version"]
    agent_version = f"mapping/{mver}"
    base = hashlib.sha256(
        f"{srid}|{mver}".encode()).hexdigest()[:24]
    domains = [record.get("licence_domain") or "unclassified"]
    specs = [{
        "proposal_type": "entity_create",
        "payload": {
            "entity_class": mapped["entity_class"],
            "attributes": mapped["attributes"],
            "source_record_id": srid,
            "geometry": mapped.get("geometry"),
            "external_ids": mapped.get("external_ids") or [],
        },
        "licence_domains": domains,
        "idempotency_key": f"map-ent-{base}",
        "agent_version": agent_version,
        "subject_refs": [f"source_record:{srid}"],
    }]
    return specs
