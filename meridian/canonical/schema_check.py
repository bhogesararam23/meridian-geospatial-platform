"""JSON Schema (Draft 2020-12) loading and validation for canonical contracts."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import jsonschema

SCHEMA_DIR = Path(__file__).resolve().parent / "schema"


@lru_cache(maxsize=None)
def _load(name: str) -> dict:
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def schema_names() -> list[str]:
    return sorted(p.name for p in SCHEMA_DIR.glob("*.schema.json"))


def validate(obj: dict, schema_name: str) -> list[str]:
    """Return list of validation error strings; empty = valid."""
    schema = _load(schema_name)
    validator = jsonschema.Draft202012Validator(schema)
    return [
        f"{'.'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
        for e in sorted(validator.iter_errors(obj), key=lambda e: list(e.absolute_path))
    ]


def is_valid(obj: dict, schema_name: str) -> bool:
    return not validate(obj, schema_name)
