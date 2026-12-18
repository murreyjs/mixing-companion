"""The shim's helpers and the `mcp` command's arguments, in process (F6 plan.md Phase 5).
`test_stdio.py` runs the real shim.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client

import mixcompanion.cli as cli
import mixcompanion.mcp_server.shim as shim
from mixcompanion.cli import main
from mixcompanion.mcp_server.daemon import DEFAULT_PORT, LOCK, DaemonError, DaemonInfo
from mixcompanion.mcp_server.shim import absolute_arguments, build_shim, ensure_daemon
from tests.mcp.support import text

# The daemon and shim are POSIX-only for now, and on Windows `os.kill(pid, 0)` would terminate
# the process it checks (IMPLEMENTATION.md §3 F6).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the daemon isn't supported on Windows yet"
)

CWD = Path("/work/session")
HOME = Path.home()

# --- absolute_arguments ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        (
            "analyze_files",
            {"paths": ["kick.wav", "/abs/bass.wav", "../stems/pad.wav"]},
            {"paths": [str(CWD / "kick.wav"), "/abs/bass.wav", str(CWD / "../stems/pad.wav")]},
        ),
        (
            "analyze_files",
            {"paths": ["a.wav"], "master_path": "mix.wav", "snapshot_path": "set.json"},
            {
                "paths": [str(CWD / "a.wav")],
                "master_path": str(CWD / "mix.wav"),
                "snapshot_path": str(CWD / "set.json"),
            },
        ),
        (
            "analyze_files",
            {"paths": ["~/Music/kick.wav"], "detail": "full"},
            {"paths": [str(HOME / "Music/kick.wav")], "detail": "full"},
        ),
        ("set_reference", {"path": "ref.wav"}, {"path": str(CWD / "ref.wav")}),
        (
            "set_reference",
            {"path": "/abs/ref.wav", "section": {"start": 1}},
            {"path": "/abs/ref.wav", "section": {"start": 1}},
        ),
        ("get_report", {"report_id": "x"}, {"report_id": "x"}),
        ("validate_suggestions", {"path": "x"}, {"path": "x"}),
    ],
)
def test_path_fields_are_made_absolute(
    tool: str, arguments: dict[str, Any], expected: dict[str, Any]
) -> None:
    assert absolute_arguments(tool, arguments, CWD) == expected


@pytest.mark.parametrize(
    "arguments",
    [{}, {"paths": "kick.wav"}, {"paths": [1, None]}, {"master_path": None}, {"path": 3}],
)
def test_values_of_the_wrong_type_are_left_for_the_daemon_to_refuse(
    arguments: dict[str, Any],
) -> None:
    for tool in ("analyze_files", "set_reference"):
        assert absolute_arguments(tool, arguments, CWD) == arguments


def test_the_arguments_passed_in_aren_t_changed() -> None:
    arguments = {"paths": ["a.wav"]}
    absolute_arguments("analyze_files", arguments, CWD)
    assert arguments == {"paths": ["a.wav"]}


# --- ensure_daemon --------------------------------------------------------------------------


class _Health(BaseHTTPRequestHandler):
    """Answers `/health` as a mixcompanion daemon of another version."""

    def do_GET(self) -> None:
        body = json.dumps({"service": "mixcompanion", "version": "0.0.0-other"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def other_version(tmp_path: Path) -> Iterator[DaemonInfo]:
    """A lock naming this process, on a port whose `/health` answers with another version."""
    server = HTTPServer(("127.0.0.1", 0), _Health)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    info = DaemonInfo(port=server.server_address[1], pid=os.getpid(), version="0.0.0-other")
    (tmp_path / LOCK).write_text(
        json.dumps({"port": info.port, "pid": info.pid, "version": info.version}),
        encoding="utf-8",
    )
    yield info
    server.shutdown()
    server.server_close()


def test_a_running_daemon_is_used(other_version: DaemonInfo, tmp_path: Path) -> None:
    assert ensure_daemon(tmp_path, port=1) == other_version


def test_a_version_mismatch_is_a_warning(
    capsys: pytest.CaptureFixture[str], other_version: DaemonInfo, tmp_path: Path
) -> None:
    ensure_daemon(tmp_path, port=1)
    err = capsys.readouterr().err
    assert "0.0.0-other" in err
    assert "warning" in err


def test_a_daemon_that_can_t_start_is_a_daemon_error(tmp_path: Path) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        with pytest.raises(DaemonError) as caught:
            ensure_daemon(tmp_path, port)
    message = str(caught.value)
    assert f"port {port}" in message
    assert str(tmp_path / "daemon.log") in message
    assert "mixcompanion serve" in message


def test_a_daemon_that_doesn_t_answer_in_time_is_stopped(tmp_path: Path) -> None:
    with pytest.raises(DaemonError) as caught:
        ensure_daemon(tmp_path, 0, timeout=0.0)
    assert "didn't answer" in str(caught.value)
    assert not (tmp_path / LOCK).exists()


class _ExitedChild:
    """A daemon process that exited at once, as one does when another daemon took the lock."""

    returncode = 1

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    def poll(self) -> int:
        return self.returncode


def test_a_daemon_another_shim_started_first_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Two shims start daemons at once: one gets the lock and the other exits. The shim whose
    daemon exited uses the one that won."""
    winner = DaemonInfo(port=47999, pid=4242, version="0.0.0-other")
    answers = iter([None, None, winner])

    def running_daemon(home: Path) -> DaemonInfo | None:
        return next(answers)

    monkeypatch.setattr(shim, "running_daemon", running_daemon)
    monkeypatch.setattr(shim.subprocess, "Popen", _ExitedChild)
    assert ensure_daemon(tmp_path, 0) == winner


def test_a_daemon_whose_mcp_endpoint_fails_is_a_tool_error(
    other_version: DaemonInfo, tmp_path: Path
) -> None:
    """`/health` answers, but `/mcp` doesn't. The shim tries twice, then says it can't reach
    the daemon."""

    async def call() -> str:
        async with Client(build_shim(tmp_path, 1, CWD)) as client:
            result = await client.call_tool("get_report", {"report_id": "x"})
            assert result.is_error
            return text(result)

    message = anyio.run(call)
    assert f"can't reach the mixcompanion daemon at http://127.0.0.1:{other_version.port}/mcp" in (
        message
    )


# --- the mcp command ------------------------------------------------------------------------


@pytest.mark.parametrize("port", ["x", "-1", "65536"])
def test_mcp_refuses_a_bad_port(capsys: pytest.CaptureFixture[str], port: str) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["mcp", "--port", port])
    assert caught.value.code == 2
    assert "--port" in capsys.readouterr().err


def test_mcp_defaults_to_the_home_and_port(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[tuple[Path, int]] = []
    monkeypatch.setenv("MIXCOMPANION_HOME", str(tmp_path))

    def fake_run(home: Path, port: int) -> None:
        calls.append((home, port))

    monkeypatch.setattr(cli, "run_shim", fake_run)
    assert main(["mcp"]) == 0
    assert calls == [(tmp_path, DEFAULT_PORT)]


def test_mcp_passes_the_home_and_port(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[tuple[Path, int]] = []

    def fake_run(home: Path, port: int) -> None:
        calls.append((home, port))

    monkeypatch.setattr(cli, "run_shim", fake_run)
    assert main(["mcp", "--home", str(tmp_path), "--port", "0"]) == 0
    assert calls == [(tmp_path, 0)]
