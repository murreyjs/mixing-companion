"""Bundled tool schemas (F6 plan.md Phase 4, goals.md Decision 10).

The MCP server shows clients the `schemas/mcp/v0` contracts. Those `$ref` other contract files
(mcp -> mix-report -> snapshot), and an MCP client resolves `$ref`s only inside the one schema
document it gets. So each tool schema is bundled: every schema it refers to is pulled into its
`$defs`. The bundled schema must give the same verdict as the contract on every fixture.

`tools/codegen.sh` writes the bundled schemas into the package, and the server reads them from
there. The packaged copies must equal a fresh bundle of `schemas/`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from mixcompanion.contracts.bundle import bundle, main
from mixcompanion.mcp_server.schemas import TOOLS, Kind, tool_schema
from tests.schemas import ID_BASE, REPO_ROOT, schema_errors

MCP_DIR = REPO_ROOT / "schemas" / "mcp" / "v0"
FIXTURES = REPO_ROOT / "schemas" / "fixtures"
F6_TOOLS = ("analyze_files", "get_report", "set_reference", "validate_suggestions")
KINDS: tuple[Kind, ...] = ("input", "output")
SCHEMA_NAMES = [f"{t.replace('_', '-')}-{k}" for t in F6_TOOLS for k in KINDS]


def _refs(node: Any) -> list[str]:
    if isinstance(node, dict):
        refs: list[str] = []
        for key, value in node.items():  # pyright: ignore[reportUnknownVariableType]
            if key == "$ref" and isinstance(value, str):
                refs.append(value)
            else:
                refs += _refs(value)
        return refs
    if isinstance(node, list):
        return [ref for item in node for ref in _refs(item)]  # pyright: ignore[reportUnknownVariableType]
    return []


def _fixtures(name: str) -> list[tuple[Path, bool]]:
    cases: list[tuple[Path, bool]] = []
    for valid in (True, False):
        folder = FIXTURES / ("valid" if valid else "invalid") / "mcp" / "v0" / name
        cases += [(p, valid) for p in sorted(folder.glob("*.json")) if p.name != "cases.json"]
    return cases


def test_the_f6_tools_are_the_only_ones_served() -> None:
    assert TOOLS == F6_TOOLS


@pytest.mark.parametrize("name", SCHEMA_NAMES)
def test_a_bundled_schema_is_self_contained(name: str) -> None:
    schema = bundle(MCP_DIR / f"{name}.schema.json")
    Draft202012Validator.check_schema(schema)
    assert schema["type"] == "object"  # MCP requires an object schema at the root
    assert all(ref.startswith("#") for ref in _refs(schema)), _refs(schema)
    assert "$id" not in schema  # a relative $ref must not resolve against the contract's $id


@pytest.mark.parametrize("name", SCHEMA_NAMES)
def test_a_bundled_schema_agrees_with_the_contract_on_every_fixture(name: str) -> None:
    schema = bundle(MCP_DIR / f"{name}.schema.json")
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    cases = _fixtures(name)
    assert cases
    for path, valid in cases:
        data = json.loads(path.read_text(encoding="utf-8"))
        contract_ok = not schema_errors(f"{ID_BASE}mcp/v0/{name}.schema.json", data)
        assert contract_ok is valid, path
        assert validator.is_valid(data) is valid, path  # pyright: ignore[reportUnknownMemberType]


def test_bundling_keeps_the_schema_s_own_definitions() -> None:
    schema = bundle(MCP_DIR / "validate-suggestions-input.schema.json")
    assert {"Suggestion", "Value"} <= set(schema["$defs"])


def _write_schema(path: Path, schema: dict[str, Any]) -> Path:
    path.write_text(json.dumps(schema), encoding="utf-8")
    return path


def test_bundling_names_another_file_s_definitions_after_its_title(tmp_path: Path) -> None:
    """Files reuse names (mix-report and snapshot both define Track), so they're kept apart."""
    _write_schema(tmp_path / "b.schema.json", {"title": "B", "$defs": {"X": {"type": "integer"}}})
    root = _write_schema(
        tmp_path / "a.schema.json",
        {
            "type": "object",
            "properties": {"x": {"$ref": "#/$defs/X"}, "y": {"$ref": "b.schema.json#/$defs/X"}},
            "$defs": {"X": {"type": "string"}},
        },
    )
    schema = bundle(root)
    assert schema["$defs"] == {"X": {"type": "string"}, "B.X": {"type": "integer"}}
    assert schema["properties"]["y"] == {"$ref": "#/$defs/B.X"}


def test_bundling_refuses_two_files_with_one_title(tmp_path: Path) -> None:
    for name in ("b", "c"):
        _write_schema(
            tmp_path / f"{name}.schema.json", {"title": "Shared", "$defs": {"X": {"type": name}}}
        )
    root = _write_schema(
        tmp_path / "a.schema.json",
        {
            "type": "object",
            "properties": {
                "b": {"$ref": "b.schema.json#/$defs/X"},
                "c": {"$ref": "c.schema.json#/$defs/X"},
            },
        },
    )
    with pytest.raises(ValueError, match="Shared"):
        bundle(root)


def test_bundling_needs_a_title_on_another_file(tmp_path: Path) -> None:
    _write_schema(tmp_path / "b.schema.json", {"$defs": {"X": {"type": "integer"}}})
    root = _write_schema(
        tmp_path / "a.schema.json",
        {"type": "object", "properties": {"x": {"$ref": "b.schema.json#/$defs/X"}}},
    )
    with pytest.raises(ValueError, match=r"b\.schema\.json.*title"):
        bundle(root)


@pytest.mark.parametrize("tool", F6_TOOLS)
@pytest.mark.parametrize("kind", KINDS)
def test_the_packaged_schema_is_a_fresh_bundle(tool: str, kind: Kind) -> None:
    name = f"{tool.replace('_', '-')}-{kind}"
    assert tool_schema(tool, kind) == bundle(MCP_DIR / f"{name}.schema.json")


def test_bundling_refuses_a_root_definition_named_like_another_file_s(tmp_path: Path) -> None:
    _write_schema(tmp_path / "b.schema.json", {"title": "B", "$defs": {"X": {"type": "integer"}}})
    root = _write_schema(
        tmp_path / "a.schema.json",
        {
            "type": "object",
            "properties": {"x": {"$ref": "#/$defs/B.X"}, "y": {"$ref": "b.schema.json#/$defs/X"}},
            "$defs": {"B.X": {"type": "string"}},
        },
    )
    with pytest.raises(ValueError, match=r"B\.X"):
        bundle(root)


def test_bundling_refuses_a_ref_to_the_whole_root(tmp_path: Path) -> None:
    root = _write_schema(
        tmp_path / "a.schema.json",
        {"title": "A", "type": "object", "properties": {"x": {"$ref": "a.schema.json"}}},
    )
    with pytest.raises(ValueError, match="refers to itself"):
        bundle(root)


def test_bundling_refuses_a_ref_into_something_other_than_defs(tmp_path: Path) -> None:
    _write_schema(tmp_path / "b.schema.json", {"title": "B", "properties": {"x": {}}})
    root = _write_schema(
        tmp_path / "a.schema.json",
        {"type": "object", "properties": {"x": {"$ref": "b.schema.json#/properties/x"}}},
    )
    with pytest.raises(ValueError, match="only refs to"):
        bundle(root)


def test_main_writes_every_mcp_schema_bundled(tmp_path: Path) -> None:
    """What `tools/codegen.sh` runs."""
    assert main([str(REPO_ROOT / "schemas"), str(tmp_path)]) == 0
    written = sorted(p.name for p in (tmp_path / "mcp" / "v0").iterdir())
    assert written == sorted(p.name for p in MCP_DIR.glob("*.schema.json"))
    name = "validate-suggestions-input.schema.json"
    assert json.loads((tmp_path / "mcp" / "v0" / name).read_text(encoding="utf-8")) == bundle(
        MCP_DIR / name
    )


def test_main_needs_two_folders(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert "usage" in capsys.readouterr().err
