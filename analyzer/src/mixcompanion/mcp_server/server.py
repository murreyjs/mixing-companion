"""The MCP server: four tools and the `advice_rules` prompt (F6 REQ-3 to REQ-8, goals.md
Decisions 8 and 10).

It's built on the SDK's low-level `Server`, not `MCPServer`, because `MCPServer` builds tool
schemas from Python signatures. Here each tool shows clients its `schemas/mcp/v0` contract,
bundled (`mcp_server.schemas`), and checks its arguments against the generated input model.

Each call:

- runs in a worker thread, since the measures are CPU-bound, one call at a time, since the
  service holds the session's reference and the store's cache
- returns structured content that validates against its output schema, dumped as `report_json`
  dumps a report, plus a short text summary
- turns bad arguments and a `ServiceError` into a tool error with the message, never a crash
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anyio.to_thread
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.shared.exceptions import MCPError
from mcp.types import (
    INVALID_PARAMS,
    CallToolRequestParams,
    CallToolResult,
    GetPromptRequestParams,
    GetPromptResult,
    ListPromptsResult,
    ListToolsResult,
    PaginatedRequestParams,
    Prompt,
    PromptMessage,
    TextContent,
    Tool,
    ToolAnnotations,
)
from pydantic import BaseModel, ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

import mixcompanion
from mixcompanion.contracts.generated.mcp.v0.analyze_files_input_schema import AnalyzeFilesInput
from mixcompanion.contracts.generated.mcp.v0.get_report_input_schema import GetReportInput
from mixcompanion.contracts.generated.mcp.v0.set_reference_input_schema import SetReferenceInput
from mixcompanion.contracts.generated.mcp.v0.set_reference_output_schema import (
    SetReferenceOutput,
)
from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_input_schema import (
    ValidateSuggestionsInput,
)
from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_output_schema import (
    Status,
    ValidateSuggestionsOutput,
)
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import MixReport
from mixcompanion.mcp_server.schemas import TOOLS, tool_schema
from mixcompanion.service.core import Service, ServiceError

__all__ = [
    "ADVICE_RULES",
    "HOST",
    "build_app",
    "build_server",
    "new_server",
    "prompt",
    "prompt_list",
    "tool_list",
]

NAME = "mixcompanion"
HOST = "127.0.0.1"
MCP_PATH = "/mcp"
HEALTH_PATH = "/health"
PROMPT = "advice_rules"
ADVICE_RULES = (Path(__file__).parent / "prompts" / "advice_rules.md").read_text(encoding="utf-8")
"""The `advice_rules` prompt, kept in its own file so it can be reviewed and evaluated (F10)."""

VALIDATE_RULE = (
    "Before showing the user any suggestion, check it with validate_suggestions and show only "
    "accepted ones. Every suggestion must cite finding IDs from the report."
)
INSTRUCTIONS = (
    "The Mixing Companion measures a mix and reports findings. You never hear the audio. "
    f"{VALIDATE_RULE} The advice_rules prompt has the full rules."
)


@dataclass(frozen=True)
class _Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    call: Callable[[Service, Any], BaseModel]
    summary: Callable[[Service, Any, Any], str]
    """(service, request, output) -> the text content."""
    read_only: bool


def _report_summary(_: Service, request: Any, report: MixReport) -> str:
    detail = getattr(request, "detail", None)
    level = "full" if detail is not None and detail.value == "full" else "summary"
    return (
        f"Mix report {report.meta.report_id} ({level}): {len(report.tracks)} tracks, "
        f"{len(report.findings)} findings. {VALIDATE_RULE}"
    )


def _reference_summary(service: Service, _: Any, output: SetReferenceOutput) -> str:
    latest = service.store.latest()
    if latest is None or latest.mix_lufs is None:
        match = "The loudness match is pending: there's no mix report to match it to yet."
    else:
        match = (
            f"Loudness-match gain against report {latest.report.meta.report_id}: "
            f"{output.loudness_match_gain_db:+.1f} dB."
        )
    return f"Reference set: {output.path}. {match}"


def _validation_summary(_: Service, __: Any, output: ValidateSuggestionsOutput) -> str:
    accepted = sum(r.status is Status.accepted for r in output.results)
    rejected = len(output.results) - accepted
    return (
        f"{accepted} accepted, {rejected} rejected. Show the user only accepted suggestions. "
        "Fix or drop each rejected one and validate again."
    )


_TOOLS = {
    t.name: t
    for t in (
        _Tool(
            "analyze_files",
            "Measure audio files (one per track, absolute paths) into a mix report, and store it. "
            "Returns the report's summary with its findings and report_id. Pass snapshot_path to "
            "tie the files to a Live set's tracks and devices, and goal_targets once the user "
            f"agrees on what the goal means. {VALIDATE_RULE}",
            AnalyzeFilesInput,
            lambda s, r: s.analyze_files(r),
            _report_summary,
            read_only=False,
        ),
        _Tool(
            "get_report",
            "Get a stored mix report by report_id: summary (default) or full, which adds "
            "per-track series.",
            GetReportInput,
            lambda s, r: s.get_report(r),
            _report_summary,
            read_only=True,
        ),
        _Tool(
            "set_reference",
            "Measure a reference track (an absolute path, optionally a section in seconds) and "
            "make it the session's reference. Returns its loudness, crest, width and band "
            "energies, and the gain that matches the latest mix's loudness to it. Later reports "
            "record it.",
            SetReferenceInput,
            lambda s, r: s.set_reference(r),
            _reference_summary,
            read_only=False,
        ),
        _Tool(
            "validate_suggestions",
            "Check suggestions against a report's findings and the Live set it was measured "
            "with: cited finding IDs, track, device, parameter and value range. Returns accepted "
            "or rejected, with reasons, per suggestion. A range_unchecked note means the value's "
            f"range wasn't checked: say so. {VALIDATE_RULE}",
            ValidateSuggestionsInput,
            lambda s, r: s.validate_suggestions(r),
            _validation_summary,
            read_only=True,
        ),
    )
}
assert tuple(_TOOLS) == TOOLS


def _dump(model: BaseModel) -> dict[str, Any]:
    """As `report_json` dumps a report: unset optional fields left out, measured nulls kept."""
    return model.model_dump(mode="json", exclude_unset=True)


def _error(message: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=message)], is_error=True)


def _arguments_error(tool: str, error: ValidationError) -> str:
    problems = [
        f"{'.'.join(str(p) for p in e['loc']) or '(arguments)'}: {e['msg']}" for e in error.errors()
    ]
    return f"invalid arguments for {tool}: " + "; ".join(problems)


def tool_list() -> ListToolsResult:
    """The tools as clients see them. The shim lists them too when the daemon can't be reached."""
    return ListToolsResult(
        tools=[
            Tool(
                name=t.name,
                description=t.description,
                input_schema=tool_schema(t.name, "input"),
                output_schema=tool_schema(t.name, "output"),
                annotations=ToolAnnotations(read_only_hint=t.read_only),
            )
            for t in _TOOLS.values()
        ]
    )


def prompt_list() -> ListPromptsResult:
    return ListPromptsResult(
        prompts=[
            Prompt(
                name=PROMPT,
                title="Mixing advice rules",
                description="How to give mixing advice from a report: cite findings, agree "
                "on the goal, and show only suggestions validate_suggestions accepted.",
            )
        ]
    )


def prompt(name: str) -> GetPromptResult:
    if name != PROMPT:
        raise MCPError(INVALID_PARAMS, f"unknown prompt: {name}")
    message = PromptMessage(role="user", content=TextContent(type="text", text=ADVICE_RULES))
    return GetPromptResult(description="Mixing advice rules", messages=[message])


def new_server(**handlers: Any) -> Server[Any]:
    """A server named and described as this service, with the given `on_*` handlers."""
    return Server(NAME, version=mixcompanion.__version__, instructions=INSTRUCTIONS, **handlers)


def build_server(service: Service) -> Server[Any]:
    """The MCP server around one service."""
    lock = threading.Lock()

    def run(tool: _Tool, request: BaseModel) -> tuple[BaseModel, str]:
        with lock:
            output = tool.call(service, request)
            return output, tool.summary(service, request, output)

    async def list_tools(
        _: ServerRequestContext[Any], __: PaginatedRequestParams | None
    ) -> ListToolsResult:
        return tool_list()

    async def call_tool(
        _: ServerRequestContext[Any], params: CallToolRequestParams
    ) -> CallToolResult:
        tool = _TOOLS.get(params.name)
        if tool is None:
            return _error(f"unknown tool: {params.name} (this server has {', '.join(TOOLS)})")
        try:
            request = tool.input_model.model_validate(params.arguments or {})
        except ValidationError as error:
            return _error(_arguments_error(tool.name, error))
        try:
            output, text = await anyio.to_thread.run_sync(run, tool, request)
        except ServiceError as error:
            return _error(str(error))
        return CallToolResult(
            content=[TextContent(type="text", text=text)], structured_content=_dump(output)
        )

    async def list_prompts(
        _: ServerRequestContext[Any], __: PaginatedRequestParams | None
    ) -> ListPromptsResult:
        return prompt_list()

    async def get_prompt(
        _: ServerRequestContext[Any], params: GetPromptRequestParams
    ) -> GetPromptResult:
        return prompt(params.name)

    return new_server(
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        on_list_prompts=list_prompts,
        on_get_prompt=get_prompt,
    )


async def _health(_: Request) -> JSONResponse:
    return JSONResponse({"service": NAME, "version": mixcompanion.__version__})


def build_app(service: Service) -> Starlette:
    """The daemon's HTTP app: MCP over streamable HTTP at `/mcp`, and `/health` for the shim.
    Bound to localhost, the SDK also refuses requests whose Host or Origin isn't local (DNS
    rebinding)."""
    return build_server(service).streamable_http_app(
        streamable_http_path=MCP_PATH,
        host=HOST,
        custom_starlette_routes=[Route(HEALTH_PATH, _health, methods=["GET"])],
    )
