"""The stdio shim, `mixcompanion mcp`, end to end (F6 plan.md Phase 5, REQ-2, goals.md
Decisions 1 and 7).

Each test launches the shim with the SDK's stdio client, as Claude Desktop does, with a temp
home and `--port 0`, so the daemon the shim starts takes a free port and records it in
`<home>/daemon.json`. The daemon is detached from the shim and outlives it, so each test stops
it by the pid in the lock.
"""

from __future__ import annotations

import os
import signal
import socket
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import anyio
import pytest
from mcp import Client, StdioServerParameters
from mcp.shared.exceptions import MCPError
from mcp.types import CallToolResult

from mixcompanion.mcp_server.daemon import read_lock, running_daemon
from tests.mcp.support import (
    COMMAND,
    F6_TOOLS,
    GOLDEN,
    LOCK,
    REFERENCE,
    START_TIMEOUT,
    STOP_TIMEOUT,
    Conversation,
    check_conversation,
    run_conversation,
    start,
    store_f6_fixture,
    text,
)

# The daemon and shim are POSIX-only for now, and on Windows `os.kill(pid, 0)` would terminate
# the process it checks (IMPLEMENTATION.md §3 F6).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the daemon isn't supported on Windows yet"
)


def _shim(home: Path, port: int = 0, cwd: Path | None = None) -> Client:
    """A client that launches the shim over stdio. The environment is passed on whole, so
    coverage follows the shim and the daemon it starts."""
    return Client(
        StdioServerParameters(
            command=COMMAND,
            args=["mcp", "--home", str(home), "--port", str(port)],
            env=dict(os.environ),
            cwd=cwd,
        )
    )


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _stop(pid: int) -> None:
    """Stops a daemon that isn't this process's child, so it can't be waited for."""
    if not _alive(pid):
        return
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + STOP_TIMEOUT
    while _alive(pid):
        if time.monotonic() > deadline:
            if sys.platform != "win32":  # no SIGKILL there, and the module is skipped anyway
                os.kill(pid, signal.SIGKILL)
            pytest.fail(f"daemon {pid} didn't stop")
        time.sleep(0.05)


@pytest.fixture
def home(tmp_path: Path) -> Iterator[Path]:
    """A temp home. Whatever daemon its lock names at the end is stopped."""
    folder = tmp_path / "home"
    yield folder
    info = read_lock(folder)
    if info is not None:
        _stop(info.pid)


def _comparable(c: Conversation) -> dict[str, Any]:
    """What must be the same over both transports. Reports differ only in their id and time."""

    def result(r: CallToolResult) -> dict[str, Any]:
        content = dict(r.structured_content or {})
        if "meta" in content:
            content["meta"] = {
                k: v for k, v in content["meta"].items() if k not in ("report_id", "created_at")
            }
        return {"is_error": r.is_error, "structured": content}

    return {
        "tools": c.listed.model_dump(mode="json"),
        "prompts": c.prompts,
        "prompt": c.prompt.model_dump(mode="json"),
        "analyze": result(c.analyze),
        "summary": result(c.summary),
        "full": result(c.full),
        "reference": result(c.reference),
        "validate": result(c.validate),
        "validate_text": text(c.validate),
        "unknown_report": result(c.unknown_report),
        "unknown_report_text": text(c.unknown_report),
    }


# --- the scripted conversation over stdio ---------------------------------------------------


def test_the_scripted_conversation_over_stdio_matches_http(tmp_path: Path, home: Path) -> None:
    """The stdio run's home and the HTTP run's are separate, so neither sees the other's
    reference or reports."""
    stdio_fixture = store_f6_fixture(home)
    http_home = tmp_path / "http-home"
    http_fixture = store_f6_fixture(http_home)
    assert stdio_fixture == http_fixture

    async def over_stdio() -> Conversation:
        async with _shim(home) as client:
            return await run_conversation(client, stdio_fixture)

    stdio = anyio.run(over_stdio)
    check_conversation(stdio)

    daemon = start(http_home)
    try:

        async def over_http() -> Conversation:
            async with Client(daemon.url) as client:
                return await run_conversation(client, http_fixture)

        http = anyio.run(over_http)
    finally:
        daemon.stop()
    assert _comparable(stdio) == _comparable(http)


# --- starting and reusing the daemon --------------------------------------------------------


def _tool_names(home: Path, port: int = 0) -> list[str]:
    async def listing() -> list[str]:
        async with _shim(home, port) as client:
            return sorted(t.name for t in (await client.list_tools()).tools)

    return anyio.run(listing)


def test_the_shim_starts_a_daemon_when_none_is_running(home: Path) -> None:
    assert not (home / LOCK).exists()
    assert _tool_names(home) == F6_TOOLS
    info = running_daemon(home)
    assert info is not None
    assert (home / "daemon.log").exists()


def test_the_daemon_outlives_the_shim_and_a_second_shim_reuses_it(home: Path) -> None:
    assert _tool_names(home) == F6_TOOLS
    first = running_daemon(home)
    assert first is not None
    assert _tool_names(home) == F6_TOOLS
    assert running_daemon(home) == first  # one lock, one process
    assert sorted(p.name for p in home.iterdir() if p.name.startswith("daemon")) == [
        "daemon.json",
        "daemon.log",
    ]


def test_the_shim_uses_a_running_daemon_it_didn_t_start(home: Path) -> None:
    store_f6_fixture(home)
    daemon = start(home)
    try:
        assert _tool_names(home, port=1) == F6_TOOLS  # port 1 would fail if it were used
        assert running_daemon(home) is not None
        assert daemon.lock["pid"] == daemon.process.pid
    finally:
        daemon.stop()


def test_a_daemon_that_stops_is_started_again(home: Path) -> None:
    async def converse() -> tuple[int, int]:
        async with _shim(home) as client:
            unknown = await client.call_tool("get_report", {"report_id": str(UUID(int=7))})
            assert "no report with id" in text(unknown)  # the daemon answered
            first = read_lock(home)
            assert first is not None
            _stop(first.pid)
            listed = await client.list_tools()
            assert sorted(t.name for t in listed.tools) == F6_TOOLS
            second = read_lock(home)
            assert second is not None
            return first.pid, second.pid

    first, second = anyio.run(converse)
    assert first != second


# --- failing cleanly ------------------------------------------------------------------------


def test_a_port_taken_by_something_else_is_a_tool_error_not_a_hang(home: Path) -> None:
    """The tools and the prompt are still listed, so the model can call a tool and show the user
    the error. Getting the prompt needs the daemon, so it's an error too."""
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]

        async def converse() -> tuple[list[str], list[str], CallToolResult, str]:
            with anyio.fail_after(START_TIMEOUT):
                async with _shim(home, port) as client:
                    names = sorted(t.name for t in (await client.list_tools()).tools)
                    prompts = [p.name for p in (await client.list_prompts()).prompts]
                    result = await client.call_tool("get_report", {"report_id": str(UUID(int=7))})
                    with pytest.raises(MCPError) as caught:
                        await client.get_prompt("advice_rules")
                    return names, prompts, result, str(caught.value)

        names, prompts, result, prompt_error = anyio.run(converse)
    assert names == F6_TOOLS
    assert prompts == ["advice_rules"]
    assert f"port {port}" in prompt_error
    assert result.is_error
    message = text(result)
    assert f"port {port}" in message
    assert "mixcompanion serve" in message
    assert str(home / "daemon.log") in message
    assert not (home / LOCK).exists()


# --- paths ----------------------------------------------------------------------------------


def test_relative_paths_resolve_against_the_shim_s_working_folder(home: Path) -> None:
    async def converse() -> tuple[CallToolResult, CallToolResult]:
        async with _shim(home, cwd=GOLDEN) as client:
            analyze = await client.call_tool("analyze_files", {"paths": ["impulse.wav"]})
            reference = await client.call_tool("set_reference", {"path": REFERENCE.name})
            return analyze, reference

    analyze, reference = anyio.run(converse)
    assert not analyze.is_error, text(analyze)
    assert not reference.is_error, text(reference)
    assert reference.structured_content is not None
    assert reference.structured_content["path"] == str(REFERENCE)
