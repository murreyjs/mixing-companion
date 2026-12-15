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

from mixcompanion.contracts.bundle import bundle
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


def test_bundling_refuses_two_definitions_with_one_name(tmp_path: Path) -> None:
    (tmp_path / "a.schema.json").write_text(
        json.dumps(
            {
                "type": "object",
                "properties": {"x": {"$ref": "b.schema.json#/$defs/X"}},
                "$defs": {"X": {"type": "string"}},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "b.schema.json").write_text(
        json.dumps({"$defs": {"X": {"type": "integer"}}}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="X"):
        bundle(tmp_path / "a.schema.json")


@pytest.mark.parametrize("tool", F6_TOOLS)
@pytest.mark.parametrize("kind", KINDS)
def test_the_packaged_schema_is_a_fresh_bundle(tool: str, kind: Kind) -> None:
    name = f"{tool.replace('_', '-')}-{kind}"
    assert tool_schema(tool, kind) == bundle(MCP_DIR / f"{name}.schema.json")
