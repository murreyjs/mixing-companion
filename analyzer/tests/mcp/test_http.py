"""The daemon, `mixcompanion serve`, over streamable HTTP (F6 plan.md Phase 4, REQ-1, goals.md
Decision 1).

Each test runs the daemon in a subprocess with a temp home. `--port 0` lets the OS pick a free
port, and the daemon records the port it got in `<home>/daemon.json`, with its pid and version.
The scripted client is the SDK's streamable HTTP client, connected to `/mcp`.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import anyio
import pytest
from mcp import Client

import mixcompanion
from mixcompanion.mcp_server.daemon import DEFAULT_PORT
from tests.mcp.support import (
    GOLDEN,
    LOCK,
    START_TIMEOUT,
    Daemon,
    check_conversation,
    health_json,
    run_conversation,
    serve,
    start,
    store_f6_fixture,
)

# The daemon and shim are POSIX-only for now, and on Windows `os.kill(pid, 0)` would terminate
# the process it checks (IMPLEMENTATION.md §3 F6).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the daemon isn't supported on Windows yet"
)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "home"


@pytest.fixture
def fixture_id(home: Path) -> UUID:
    return store_f6_fixture(home)


@pytest.fixture
def daemon(home: Path, fixture_id: UUID) -> Iterator[Daemon]:
    running = start(home)
    yield running
    running.stop()


def _dead_pid() -> int:
    """A pid that isn't running: a child that has already exited and been reaped."""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _lan_address() -> str | None:
    """This machine's address on its default route, if it has one that isn't loopback. A UDP
    connect sends nothing; it only picks the route."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))  # TEST-NET-1, never routed anywhere real
            address = sock.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") or address == "0.0.0.0" else address


# --- the scripted conversation over HTTP ----------------------------------------------------


def test_the_scripted_conversation_over_http(daemon: Daemon, fixture_id: UUID) -> None:
    async def converse() -> None:
        async with Client(daemon.url) as client:
            check_conversation(await run_conversation(client, fixture_id))

    anyio.run(converse)


def test_reports_survive_a_daemon_restart(home: Path) -> None:
    first = start(home)

    async def analyze() -> str:
        async with Client(first.url) as client:
            result = await client.call_tool(
                "analyze_files",
                {"paths": [str(GOLDEN / "impulse.wav")]},
            )
            assert result.structured_content is not None
            return result.structured_content["meta"]["report_id"]

    report_id = anyio.run(analyze)
    assert first.stop() == 0
    second = start(home)

    async def get() -> bool:
        async with Client(second.url) as client:
            result = await client.call_tool("get_report", {"report_id": report_id})
            return not result.is_error

    try:
        assert anyio.run(get)
    finally:
        second.stop()


# --- the lock file and /health --------------------------------------------------------------


def test_the_lock_records_port_pid_and_version(daemon: Daemon) -> None:
    lock = daemon.lock
    assert lock["pid"] == daemon.process.pid
    assert lock["version"] == mixcompanion.__version__
    assert 0 < lock["port"] < 65536


def test_health_returns_the_version(daemon: Daemon) -> None:
    expected = {"service": "mixcompanion", "version": mixcompanion.__version__}
    assert health_json(daemon.port) == expected


def test_a_clean_stop_removes_the_lock(daemon: Daemon) -> None:
    assert daemon.stop() == 0
    assert not (daemon.home / LOCK).exists()


def test_a_second_serve_on_the_same_home_exits(daemon: Daemon) -> None:
    second = serve(daemon.home, "--port", "0")
    _, err = second.communicate(timeout=START_TIMEOUT)
    assert second.returncode == 1
    assert "already running" in err
    assert str(daemon.port) in err
    assert daemon.lock["pid"] == daemon.process.pid  # the running daemon's lock is untouched


def test_a_lock_naming_a_dead_process_is_replaced(home: Path) -> None:
    home.mkdir(parents=True)
    stale = {"port": _free_port(), "pid": _dead_pid(), "version": "0.0.0"}
    (home / LOCK).write_text(json.dumps(stale), encoding="utf-8")
    running = start(home)
    try:
        assert running.lock["pid"] == running.process.pid
    finally:
        running.stop()


def test_a_lock_naming_a_live_process_that_doesn_t_answer_is_replaced(home: Path) -> None:
    home.mkdir(parents=True)
    stale = {"port": _free_port(), "pid": os.getpid(), "version": "0.0.0"}
    (home / LOCK).write_text(json.dumps(stale), encoding="utf-8")
    running = start(home)
    try:
        assert running.lock["pid"] == running.process.pid
    finally:
        running.stop()


def test_a_port_taken_by_something_else_is_a_clear_error(home: Path) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        process = serve(home, "--port", str(port))
        _, err = process.communicate(timeout=START_TIMEOUT)
    assert process.returncode == 1
    assert f"port {port}" in err
    assert not (home / LOCK).exists()


def test_the_default_port_is_47801() -> None:
    assert DEFAULT_PORT == 47801


# --- localhost only -------------------------------------------------------------------------


def test_the_daemon_answers_on_loopback(daemon: Daemon) -> None:
    with socket.create_connection(("127.0.0.1", daemon.port), timeout=2):
        pass


def test_the_daemon_refuses_the_lan_address(daemon: Daemon) -> None:
    address = _lan_address()
    if address is None:
        pytest.skip("this machine has no non-loopback IPv4 address")
    with pytest.raises(OSError), socket.create_connection((address, daemon.port), timeout=2):
        pass


def test_the_daemon_refuses_a_foreign_host_header(daemon: Daemon) -> None:
    """DNS rebinding: a page on another origin that resolves to 127.0.0.1 must be refused."""
    request = urllib.request.Request(
        daemon.url,
        data=b"{}",
        headers={"Host": "evil.example", "Content-Type": "application/json"},
        method="POST",
    )
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(request, timeout=2)
    assert caught.value.code in (400, 403, 421)
