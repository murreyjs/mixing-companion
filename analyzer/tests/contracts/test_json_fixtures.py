"""Every JSON fixture in schemas/fixtures is checked against its schema (F2).

Layout (docs/contracts/README.md): schemas/fixtures/{valid,invalid}/<contract>/<version>/
<schema-name>/<case>.json is checked against schemas/<contract>/<version>/<schema-name>.schema.json.
Documentation examples in schemas/<contract>/<version>/examples/*.json are valid fixtures for the
contract's main schema, <contract>.schema.json. Each invalid folder has a cases.json naming, per
fixture, the JSON Pointer where the error is reported. jsonschema decides valid vs invalid; valid
fixtures must also round-trip through the generated pydantic model.
"""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, cast

import pytest
from jsonschema import Draft202012Validator, ValidationError
from pydantic import BaseModel
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMAS = REPO_ROOT / "schemas"
FIXTURES = SCHEMAS / "fixtures"
ID_BASE = "https://mixcompanion.invalid/schemas/"
GENERATED_PACKAGE = "mixcompanion.contracts.generated"


@dataclass(frozen=True)
class SchemaFile:
    path: Path
    contract: str
    version: str
    name: str

    @property
    def expected_id(self) -> str:
        return f"{ID_BASE}{self.contract}/{self.version}/{self.name}.schema.json"


@dataclass(frozen=True)
class Fixture:
    path: Path
    contract: str
    version: str
    schema_name: str

    @property
    def schema_id(self) -> str:
        return f"{ID_BASE}{self.contract}/{self.version}/{self.schema_name}.schema.json"

    def __str__(self) -> str:
        return str(self.path.relative_to(SCHEMAS))


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _schema_files() -> list[SchemaFile]:
    files: list[SchemaFile] = []
    for path in sorted(SCHEMAS.glob("*/*/*.schema.json")):
        version_dir = path.parent
        files.append(
            SchemaFile(
                path=path,
                contract=version_dir.parent.name,
                version=version_dir.name,
                name=path.name.removesuffix(".schema.json"),
            )
        )
    return files


def _is_binary_dir(folder: Path) -> bool:
    """Binary frame fixtures (.bin + .expected.json) are checked by test_probe_frames.py."""
    return any(folder.glob("*.bin"))


def _fixtures(kind: str) -> list[Fixture]:
    found: list[Fixture] = []
    for path in sorted((FIXTURES / kind).glob("*/*/*/*.json")):
        if path.name == "cases.json" or _is_binary_dir(path.parent):
            continue
        schema_dir = path.parent
        found.append(
            Fixture(
                path=path,
                contract=schema_dir.parent.parent.name,
                version=schema_dir.parent.name,
                schema_name=schema_dir.name,
            )
        )
    return found


def _examples() -> list[Fixture]:
    return [
        Fixture(
            path=path,
            contract=path.parent.parent.parent.name,
            version=path.parent.parent.name,
            schema_name=path.parent.parent.parent.name,
        )
        for path in sorted(SCHEMAS.glob("*/*/examples/*.json"))
    ]


def _invalid_dirs() -> list[Path]:
    return sorted(
        p for p in (FIXTURES / "invalid").glob("*/*/*") if p.is_dir() and not _is_binary_dir(p)
    )


@cache
def _registry() -> Registry[Any]:
    resources: list[tuple[str, Resource[Any]]] = []
    for schema in _schema_files():
        contents = _load_json(schema.path)
        resources.append((contents["$id"], DRAFT202012.create_resource(contents)))
    return Registry[Any]().with_resources(resources)


def _validator(schema_id: str) -> Draft202012Validator:
    registry = _registry()
    schema = registry.contents(schema_id)
    return Draft202012Validator(
        schema,
        registry=registry,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


def _errors(schema_id: str, data: Any) -> list[ValidationError]:
    # jsonschema's iter_errors overloads are partly untyped; it yields ValidationError.
    validator = _validator(schema_id)
    return list(validator.iter_errors(data))  # pyright: ignore[reportUnknownMemberType]


def _pointer(error: ValidationError) -> str:
    parts = (str(p).replace("~", "~0").replace("/", "~1") for p in error.absolute_path)
    return "".join(f"/{p}" for p in parts)


def _all_pointers(errors: list[ValidationError]) -> set[str]:
    pointers: set[str] = set()
    for error in errors:
        pointers.add(_pointer(error))
        pointers |= _all_pointers(list(error.context or []))
    return pointers


def _model(fixture: Fixture) -> type[BaseModel]:
    version_dir = SCHEMAS / fixture.contract / fixture.version
    schema_path = version_dir / f"{fixture.schema_name}.schema.json"
    title = cast(str, _load_json(schema_path)["title"])
    module_name = ".".join(
        [
            GENERATED_PACKAGE,
            fixture.contract.replace("-", "_"),
            fixture.version,
            fixture.schema_name.replace("-", "_") + "_schema",
        ]
    )
    model = getattr(importlib.import_module(module_name), title)
    assert isinstance(model, type) and issubclass(model, BaseModel)
    return model


SCHEMA_FILES = _schema_files()
VALID = _fixtures("valid") + _examples()
INVALID = _fixtures("invalid")


def test_fixture_folders_name_existing_schemas() -> None:
    known = {(s.contract, s.version, s.name) for s in SCHEMA_FILES}
    for fixture in VALID + INVALID:
        assert (fixture.contract, fixture.version, fixture.schema_name) in known, (
            f"{fixture}: no schema {fixture.schema_id}"
        )


def test_mix_report_has_documentation_examples() -> None:
    names = {f.path.name for f in VALID if "examples" in f.path.parts}
    assert {"report.json", "remeasure.json"} <= names


def test_every_schema_has_valid_and_invalid_fixtures() -> None:
    valid = {(f.contract, f.version, f.schema_name) for f in VALID}
    invalid = {(f.contract, f.version, f.schema_name) for f in INVALID}
    for schema in SCHEMA_FILES:
        key = (schema.contract, schema.version, schema.name)
        assert key in valid, f"{schema.path.name} has no valid fixtures"
        assert key in invalid, f"{schema.path.name} has no invalid fixtures"


def test_schema_titles_are_unique() -> None:
    # Titles name the generated types, and the TS index exports them all from one module.
    titles = [cast(str, _load_json(s.path)["title"]) for s in SCHEMA_FILES]
    duplicates = sorted({t for t in titles if titles.count(t) > 1})
    assert duplicates == []


@pytest.mark.parametrize("schema", SCHEMA_FILES, ids=lambda s: s.path.name)
def test_schema_is_well_formed(schema: SchemaFile) -> None:
    contents = _load_json(schema.path)
    Draft202012Validator.check_schema(contents)
    assert contents["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert contents["$id"] == schema.expected_id
    assert isinstance(contents.get("title"), str)


@pytest.mark.parametrize("folder", _invalid_dirs(), ids=lambda p: str(p.relative_to(FIXTURES)))
def test_invalid_manifest_matches_files(folder: Path) -> None:
    manifest = folder / "cases.json"
    assert manifest.is_file(), f"{folder} has no cases.json"
    cases = cast(dict[str, Any], _load_json(manifest))
    files = {p.name for p in folder.glob("*.json") if p.name != "cases.json"}
    assert set(cases) == files
    for name, case in cases.items():
        assert set(case) == {"pointer", "reason"}, name
        assert case["pointer"] == "" or case["pointer"].startswith("/"), name


@pytest.mark.parametrize("fixture", VALID, ids=str)
def test_valid_fixture_validates(fixture: Fixture) -> None:
    errors = _errors(fixture.schema_id, _load_json(fixture.path))
    assert errors == []


@pytest.mark.parametrize("fixture", VALID, ids=str)
def test_valid_fixture_round_trips_through_model(fixture: Fixture) -> None:
    data = _load_json(fixture.path)
    model = _model(fixture).model_validate(data)
    assert model.model_dump(mode="json", by_alias=True, exclude_unset=True) == data


@pytest.mark.parametrize("fixture", INVALID, ids=str)
def test_invalid_fixture_is_rejected_at_pointer(fixture: Fixture) -> None:
    cases = cast(dict[str, Any], _load_json(fixture.path.parent / "cases.json"))
    expected = cast(str, cases[fixture.path.name]["pointer"])
    errors = _errors(fixture.schema_id, _load_json(fixture.path))
    assert errors, "fixture was accepted"
    assert expected in _all_pointers(errors)
