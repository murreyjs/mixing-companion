"""The daemon's lock helpers and the `serve` command's arguments, in process (F6 plan.md
Phase 4). `test_http.py` runs the real daemon.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

import mixcompanion.cli as cli
from mixcompanion.cli import main
from mixcompanion.mcp_server.daemon import (
    DEFAULT_PORT,
    LOCK,
    DaemonError,
    DaemonInfo,
    read_lock,
    running_daemon,
)

# The daemon and shim are POSIX-only for now, and on Windows `os.kill(pid, 0)` would terminate
# the process it checks (IMPLEMENTATION.md §3 F6).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the daemon isn't supported on Windows yet"
)


@pytest.mark.parametrize("port", ["x", "1.5", "-1", "65536"])
def test_serve_refuses_a_bad_port(capsys: pytest.CaptureFixture[str], port: str) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["serve", "--port", port])
    assert caught.value.code == 2
    assert "--port" in capsys.readouterr().err


def test_serve_defaults_to_the_home_and_port(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[Path, int]] = []
    monkeypatch.setenv("MIXCOMPANION_HOME", str(tmp_path))

    def fake_serve(home: Path, port: int) -> None:
        calls.append((home, port))

    monkeypatch.setattr(cli, "serve", fake_serve)
    assert main(["serve"]) == 0
    assert calls == [(tmp_path, DEFAULT_PORT)]


def test_serve_reports_a_daemon_error(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(home: Path, port: int) -> None:
        raise DaemonError("already running")

    monkeypatch.setattr(cli, "serve", fail)
    assert main(["serve", "--home", str(tmp_path)]) == 1
    assert capsys.readouterr().err == "error: already running\n"


@pytest.mark.parametrize(
    "text", ["", "{", "[]", '{"port": 1}', '{"port": "x", "pid": 1, "version": ""}']
)
def test_an_unreadable_lock_is_no_lock(tmp_path: Path, text: str) -> None:
    (tmp_path / LOCK).write_text(text, encoding="utf-8")
    assert read_lock(tmp_path) is None
    assert running_daemon(tmp_path) is None


def test_no_lock_is_no_daemon(tmp_path: Path) -> None:
    assert running_daemon(tmp_path) is None


def test_a_lock_whose_port_doesn_t_answer_is_no_daemon(tmp_path: Path) -> None:
    """pid 1 (init or launchd) is alive, but signalling it is refused unless we're root. It
    still counts as alive, so the lock is judged by its port, where nothing answers."""
    (tmp_path / LOCK).write_text('{"port": 1, "pid": 1, "version": "0"}', encoding="utf-8")
    assert read_lock(tmp_path) == DaemonInfo(port=1, pid=1, version="0")
    assert running_daemon(tmp_path) is None
