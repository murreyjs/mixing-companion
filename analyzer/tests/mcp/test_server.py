"""The MCP server, in process (F6 plan.md Phase 4, REQ-3 to REQ-8, goals.md Decisions 8 and 10).

The SDK's client connects to the server object directly, so these run without a socket. The
HTTP tests (`test_http.py`) run the same scripted conversation against the daemon.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from mcp import Client, MCPError
from mcp.types import TextContent

from mixcompanion.mcp_server.schemas import tool_schema
from mixcompanion.mcp_server.server import ADVICE_RULES, build_server
from mixcompanion.service.core import Service
from mixcompanion.service.store import ReportStore
from tests.mcp.support import (
    ACCEPTED,
    F6_TOOLS,
    REFERENCE,
    TRACKS,
    check_conversation,
    run_conversation,
    store_f6_fixture,
    text,
)

pytestmark = pytest.mark.anyio

PROMPTS_DIR = (
    Path(__file__).resolve().parents[2] / "src" / "mixcompanion" / "mcp_server" / "prompts"
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "home"


@pytest.fixture
def fixture_id(home: Path) -> UUID:
    return store_f6_fixture(home)


@pytest.fixture
def client(home: Path) -> Client:
    return Client(build_server(Service(ReportStore(home))))


# --- the scripted conversation ----------------------------------------------------------------


async def test_the_scripted_conversation(client: Client, fixture_id: UUID) -> None:
    async with client:
        check_conversation(await run_conversation(client, fixture_id))


# --- tools ----------------------------------------------------------------------------------


async def test_only_the_f6_tools_are_listed(client: Client) -> None:
    async with client:
        tools = (await client.list_tools()).tools
    assert sorted(t.name for t in tools) == F6_TOOLS


async def test_the_tools_expose_the_contract_schemas(client: Client) -> None:
    async with client:
        tools = (await client.list_tools()).tools
    for tool in tools:
        assert tool.input_schema == tool_schema(tool.name, "input"), tool.name
        assert tool.output_schema == tool_schema(tool.name, "output"), tool.name


async def test_every_tool_has_a_description(client: Client) -> None:
    async with client:
        tools = (await client.list_tools()).tools
    assert all(t.description for t in tools)


@pytest.mark.parametrize("name", ["analyze_files", "validate_suggestions"])
async def test_the_descriptions_repeat_the_validation_rule(client: Client, name: str) -> None:
    async with client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    description = tools[name].description or ""
    assert "validate_suggestions" in description
    assert "only accepted" in description.lower()


async def test_analyze_files_text_names_the_report(client: Client) -> None:
    async with client:
        result = await client.call_tool("analyze_files", {"paths": [str(p) for p in TRACKS]})
    assert result.structured_content is not None
    assert result.structured_content["meta"]["report_id"] in text(result)


async def test_set_reference_with_no_report_says_the_match_is_pending(client: Client) -> None:
    async with client:
        result = await client.call_tool("set_reference", {"path": str(REFERENCE)})
    assert result.structured_content is not None
    assert result.structured_content["loudness_match_gain_db"] == 0
    assert "pending" in text(result)


async def test_set_reference_after_a_report_doesn_t_say_pending(client: Client) -> None:
    async with client:
        await client.call_tool("analyze_files", {"paths": [str(p) for p in TRACKS]})
        result = await client.call_tool("set_reference", {"path": str(REFERENCE)})
    assert not result.is_error, text(result)
    assert "pending" not in text(result)


# --- errors come back as tool errors --------------------------------------------------------


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("get_report", {"report_id": str(UUID(int=7))}, "no report with id"),
        (
            "validate_suggestions",
            {"report_id": str(UUID(int=7)), "suggestions": [ACCEPTED]},
            "no report with id",
        ),
        ("analyze_files", {"paths": ["Kick.wav"]}, "absolute"),
        ("analyze_files", {"paths": ["/nowhere/Kick.wav"]}, "Kick.wav"),
        ("set_reference", {"path": "ref.wav"}, "absolute"),
        ("analyze_files", {}, "paths"),
        ("analyze_files", {"paths": ["/a.wav"], "colour": "red"}, "colour"),
        ("get_report", {"report_id": "not-a-uuid"}, "report_id"),
        ("listen", {}, "listen"),
    ],
)
async def test_a_bad_call_is_a_tool_error(
    client: Client, tool: str, arguments: dict[str, Any], message: str
) -> None:
    async with client:
        result = await client.call_tool(tool, arguments)
        assert result.is_error
        assert message in text(result)
        # The server is still serving after the error.
        assert len((await client.list_tools()).tools) == len(F6_TOOLS)


# --- the advice_rules prompt ----------------------------------------------------------------


async def test_the_prompt_is_listed_with_a_description(client: Client) -> None:
    async with client:
        prompts = (await client.list_prompts()).prompts
    assert [p.name for p in prompts] == ["advice_rules"]
    assert prompts[0].description


async def test_the_prompt_serves_the_reviewed_text(client: Client) -> None:
    async with client:
        result = await client.get_prompt("advice_rules")
    [message] = result.messages
    assert message.role == "user"
    assert isinstance(message.content, TextContent)
    assert message.content.text == ADVICE_RULES
    assert (PROMPTS_DIR / "advice_rules.md").read_text(encoding="utf-8") == ADVICE_RULES


@pytest.mark.parametrize(
    "rule",
    [
        "finding ID",  # cite finding IDs
        "goal_targets",  # state the goal-to-feature mapping and send it
        "validate_suggestions",  # validate before showing anything
        "only accepted",  # show only accepted suggestions
        "validate again",  # on a rejection, fix or drop it and validate again
        "heard",  # never claim to have heard the audio
        "range_unchecked",  # say when a range wasn't checked
    ],
)
def test_the_prompt_covers_each_advice_rule(rule: str) -> None:
    assert rule in ADVICE_RULES


async def test_an_unknown_prompt_is_an_error(client: Client) -> None:
    async with client:
        with pytest.raises(MCPError, match="nope"):
            await client.get_prompt("nope")
