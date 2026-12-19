"""The stdio shim, `mixcompanion mcp` (F6 REQ-2, goals.md Decisions 1 and 7).

Claude Desktop runs local MCP servers only as stdio processes. The shim is what it launches.
It finds the daemon through `<home>/daemon.json`, or starts one (`mixcompanion serve`, detached,
its output going to `<home>/daemon.log`), and forwards `tools/list`, `tools/call`,
`prompts/list` and `prompts/get` to it through the SDK's HTTP client. Schemas, results and
errors pass through unchanged. The daemon outlives the shim, so the next chat, and F7 and F8,
find it running.

- The daemon is found or started on the first request, not at launch, so the client's
  handshake is never held up. If a request can't connect, the shim looks again, starting a
  daemon if none answers, and retries once.
- If no daemon can be reached, the tools are still listed, from the shim's own copy of the
  package, and a tool call returns an error that says why and how to start the daemon. The
  model can then tell the user.
- Path fields are made absolute against the shim's working folder, and `~` is expanded, before
  forwarding: the daemon refuses relative paths (Decision 7).
- `--port` is only used to start a daemon. A running one is found by its lock, on any port.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, TypeVar

import anyio
import anyio.to_thread
from mcp import Client
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import MCPError
from mcp.types import (
    INTERNAL_ERROR,
    CallToolRequestParams,
    CallToolResult,
    GetPromptRequestParams,
    GetPromptResult,
    ListPromptsResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
)

import mixcompanion
from mixcompanion.mcp_server.daemon import DaemonError, DaemonInfo, running_daemon
from mixcompanion.mcp_server.server import HOST, MCP_PATH, new_server, prompt_list, tool_list

__all__ = ["START_TIMEOUT", "absolute_arguments", "ensure_daemon", "run"]

START_TIMEOUT = 10.0
LOG = "daemon.log"
POLL = 0.1
PATH_FIELDS = {
    "analyze_files": ("paths", "master_path", "snapshot_path"),
    "set_reference": ("path",),
}
"""The path fields of each tool. `paths` is a list; the others are strings."""

_T = TypeVar("_T")


# --- paths ----------------------------------------------------------------------------------


def _absolute(value: Any, cwd: Path) -> Any:
    if not isinstance(value, str):
        return value
    path = Path(value).expanduser()
    return str(path if path.is_absolute() else cwd / path)


def absolute_arguments(tool: str, arguments: dict[str, Any], cwd: Path) -> dict[str, Any]:
    """A copy of the arguments with the tool's path fields made absolute against `cwd`. Values
    of the wrong type are left as they are, for the daemon to refuse."""
    result = dict(arguments)
    for field in PATH_FIELDS.get(tool, ()):
        value = result.get(field)
        if field == "paths":
            if isinstance(value, list):
                result[field] = [_absolute(v, cwd) for v in value]  # pyright: ignore[reportUnknownVariableType]
        elif isinstance(value, str):
            result[field] = _absolute(value, cwd)
    return result


# --- finding or starting the daemon ---------------------------------------------------------


def _last_line(log: Path) -> str:
    """The log's last line that isn't blank. The shim created the log, so it's there."""
    lines = [line.strip() for line in log.read_text(encoding="utf-8").splitlines()]
    return next((line for line in reversed(lines) if line), "")


def _start(home: Path, port: int, timeout: float) -> DaemonInfo:
    home.mkdir(parents=True, exist_ok=True)
    log = home / LOG
    with log.open("a", encoding="utf-8") as out:
        command = [sys.executable, "-m", "mixcompanion.cli", "serve"]
        child = subprocess.Popen(
            [*command, "--home", str(home), "--port", str(port)],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,  # not stopped with the shim, or by the client killing it
        )
    by_hand = f"Start it with `mixcompanion serve --home {home}` to see why, or read {log}."
    deadline = time.monotonic() + timeout
    while True:
        info = running_daemon(home)
        if info is not None:
            # The shim is the daemon's parent until it exits. Waiting in the background reaps
            # the daemon if it stops first, so it doesn't stay a zombie.
            threading.Thread(target=child.wait, daemon=True).start()
            return info
        if child.poll() is not None:
            info = running_daemon(home)  # another shim's daemon may have started first
            if info is not None:
                return info
            reason = _last_line(log).removeprefix("error: ") or f"exit status {child.returncode}"
            raise DaemonError(f"the mixcompanion daemon didn't start: {reason} {by_hand}")
        if time.monotonic() >= deadline:
            child.terminate()
            child.wait()
            raise DaemonError(
                f"the mixcompanion daemon didn't answer within {timeout:g} s, so it was "
                f"stopped. {by_hand}"
            )
        time.sleep(POLL)


def ensure_daemon(home: Path, port: int, timeout: float = START_TIMEOUT) -> DaemonInfo:
    """The daemon running for `home`, started on `port` if none answers. A version other than
    the shim's is a warning on stderr. Raises `DaemonError` if no daemon can be reached."""
    info = running_daemon(home)
    if info is None:
        info = _start(home, port, timeout)
    if info.version != mixcompanion.__version__:
        print(
            f"mixcompanion mcp: warning: the daemon is version {info.version} and this shim is "
            f"{mixcompanion.__version__}. Stop the daemon to have the next request start a new "
            "one.",
            file=sys.stderr,
        )
    return info


# --- the stdio server -----------------------------------------------------------------------


class _Daemon:
    """The shim's link to the daemon. Each request gets its own short HTTP session, so a
    restarted daemon is picked up without stale sessions."""

    def __init__(self, home: Path, port: int) -> None:
        self.home = home
        self.port = port
        self._url: str | None = None

    async def _find(self, again: bool) -> str:
        if self._url is None or again:
            info = await anyio.to_thread.run_sync(ensure_daemon, self.home, self.port)
            self._url = f"http://{HOST}:{info.port}{MCP_PATH}"
        return self._url

    async def forward(self, request: Callable[[Client], Awaitable[_T]]) -> _T:
        """The request's answer from the daemon. Raises `DaemonError` if none can be reached.
        An `MCPError` from the daemon is raised as it is."""
        failure: Exception | None = None
        for again in (False, True):
            url = await self._find(again)
            async with AsyncExitStack() as stack:
                try:
                    client = await stack.enter_async_context(Client(url, cache=None))
                except Exception as error:  # the SDK wraps connect errors in groups
                    failure = error
                    continue
                return await request(client)
        raise DaemonError(f"can't reach the mixcompanion daemon at {self._url}: {failure}")


def _error(message: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=message)], is_error=True)


def build_shim(home: Path, port: int, cwd: Path) -> Server[Any]:
    """The stdio server that forwards to the daemon for `home`."""
    daemon = _Daemon(home, port)

    async def list_tools(
        _: ServerRequestContext[Any], __: PaginatedRequestParams | None
    ) -> ListToolsResult:
        try:
            return await daemon.forward(lambda c: c.list_tools())
        except DaemonError as error:
            print(f"mixcompanion mcp: {error}", file=sys.stderr)
            return tool_list()

    async def call_tool(
        _: ServerRequestContext[Any], params: CallToolRequestParams
    ) -> CallToolResult:
        arguments = absolute_arguments(params.name, params.arguments or {}, cwd)
        try:
            return await daemon.forward(lambda c: c.call_tool(params.name, arguments))
        except DaemonError as error:
            return _error(str(error))

    async def list_prompts(
        _: ServerRequestContext[Any], __: PaginatedRequestParams | None
    ) -> ListPromptsResult:
        try:
            return await daemon.forward(lambda c: c.list_prompts())
        except DaemonError:
            return prompt_list()

    async def get_prompt(
        _: ServerRequestContext[Any], params: GetPromptRequestParams
    ) -> GetPromptResult:
        try:
            return await daemon.forward(lambda c: c.get_prompt(params.name, params.arguments))
        except DaemonError as error:
            raise MCPError(INTERNAL_ERROR, str(error)) from error

    return new_server(
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        on_list_prompts=list_prompts,
        on_get_prompt=get_prompt,
    )


def run(home: Path, port: int) -> None:
    """Serves MCP over stdin and stdout until the client closes them."""
    server = build_shim(home, port, Path(os.getcwd()))

    async def main() -> None:
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    anyio.run(main)
