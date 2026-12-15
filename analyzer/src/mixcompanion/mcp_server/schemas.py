"""The tool schemas the MCP server shows clients (F6, goals.md Decisions 8 and 10).

They are the `schemas/mcp/v0` contracts, bundled into self-contained documents by
`tools/codegen.sh` (`mixcompanion.contracts.bundle`) and shipped in the package.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any, Literal, cast

__all__ = ["TOOLS", "Kind", "tool_schema"]

TOOLS = ("analyze_files", "get_report", "set_reference", "validate_suggestions")
"""The tools F6 serves. `snapshot`, `listen` and `remeasure` come with F7, F8 and F9."""

Kind = Literal["input", "output"]

_BUNDLED = (
    Path(__file__).resolve().parents[1] / "contracts" / "generated" / "bundled" / "mcp" / "v0"
)


@cache
def _load(tool: str, kind: Kind) -> dict[str, Any]:
    path = _BUNDLED / f"{tool.replace('_', '-')}-{kind}.schema.json"
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def tool_schema(tool: str, kind: Kind) -> dict[str, Any]:
    """The bundled contract schema of a tool's input or output. A fresh copy each call."""
    return json.loads(json.dumps(_load(tool, kind)))
