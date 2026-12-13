"""The JSON Schema registry shared by the contract tests (F2) and the report tests (F4).

Every `schemas/<contract>/<version>/*.schema.json` is registered under its `$id`, so `$ref`s
between contracts resolve. Validators check formats (uuid, date-time) as well.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = REPO_ROOT / "schemas"
ID_BASE = "https://mixcompanion.invalid/schemas/"
MIX_REPORT_ID = f"{ID_BASE}mix-report/v0/mix-report.schema.json"
SNAPSHOT_ID = f"{ID_BASE}snapshot/v0/snapshot.schema.json"


@cache
def schema_registry() -> Registry[Any]:
    resources: list[tuple[str, Resource[Any]]] = []
    for path in sorted(SCHEMAS.glob("*/*/*.schema.json")):
        contents = json.loads(path.read_text(encoding="utf-8"))
        resources.append((contents["$id"], DRAFT202012.create_resource(contents)))
    return Registry[Any]().with_resources(resources)


def schema_validator(schema_id: str) -> Draft202012Validator:
    registry = schema_registry()
    return Draft202012Validator(
        registry.contents(schema_id),
        registry=registry,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


def schema_errors(schema_id: str, data: Any) -> list[str]:
    """Each error as '<JSON pointer>: <message>', empty when `data` is valid."""
    errors = schema_validator(schema_id).iter_errors(data)  # pyright: ignore[reportUnknownMemberType]
    return [f"/{'/'.join(str(p) for p in e.absolute_path)}: {e.message}" for e in errors]
