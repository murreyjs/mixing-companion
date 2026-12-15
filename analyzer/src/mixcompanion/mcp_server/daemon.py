"""The daemon, `mixcompanion serve` (F6 REQ-1, goals.md Decision 1).

One long-running process per user serves MCP over streamable HTTP on `127.0.0.1` only. Later
features add the probe server (F3) and the device link (F7) to it. While it runs, the lock
file `<home>/daemon.json` records its port, pid and version, so a second daemon on the same
home refuses to start and the stdio shim (Phase 5) can find it.

A lock counts only if its process is alive and its port answers `/health` as this service. A
stale lock (a crash, or a reused pid) is replaced. A clean stop (SIGTERM or Ctrl-C) removes it.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from types import FrameType
from typing import Any

import uvicorn

import mixcompanion
from mixcompanion.mcp_server.server import HEALTH_PATH, HOST, NAME, build_app
from mixcompanion.service.core import Service
from mixcompanion.service.store import ReportStore

__all__ = ["DEFAULT_PORT", "LOCK", "DaemonError", "DaemonInfo", "running_daemon", "serve"]

DEFAULT_PORT = 47801
LOCK = "daemon.json"
HEALTH_TIMEOUT = 2.0


class DaemonError(Exception):
    """The daemon can't start. The message says why."""


@dataclass(frozen=True)
class DaemonInfo:
    port: int
    pid: int
    version: str


def read_lock(home: Path) -> DaemonInfo | None:
    """The lock's contents, or None when there's no lock or it can't be read."""
    try:
        data: dict[str, Any] = json.loads((home / LOCK).read_text(encoding="utf-8"))
        return DaemonInfo(
            port=int(data["port"]), pid=int(data["pid"]), version=str(data["version"])
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_lock(home: Path, info: DaemonInfo) -> None:
    home.mkdir(parents=True, exist_ok=True)
    temp = home / (LOCK + ".tmp")
    temp.write_text(json.dumps(asdict(info)) + "\n", encoding="utf-8")
    temp.replace(home / LOCK)


def _remove_lock(home: Path) -> None:
    """Removes the lock if it's this process's."""
    info = read_lock(home)
    if info is not None and info.pid == os.getpid():
        (home / LOCK).unlink(missing_ok=True)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # alive, but another user's
        return True
    return True


def health(port: int) -> dict[str, Any] | None:
    """What `/health` on the port answers, or None if nothing answers it as JSON."""
    url = f"http://{HOST}:{port}{HEALTH_PATH}"
    try:
        with urllib.request.urlopen(url, timeout=HEALTH_TIMEOUT) as response:
            data = json.loads(response.read())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None  # pyright: ignore[reportUnknownVariableType]


def running_daemon(home: Path) -> DaemonInfo | None:
    """The daemon the lock names, if it's alive and answers as this service."""
    info = read_lock(home)
    if info is None or not _alive(info.pid):
        return None
    answer = health(info.port)
    if answer is None or answer.get("service") != NAME:
        return None
    return info


def _bind(port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, port))
    except OSError as error:
        sock.close()
        raise DaemonError(
            f"can't listen on {HOST} port {port}: {error.strerror or error}. "
            "Another program may be using it; pick another with --port."
        ) from error
    return sock


def _exit_cleanly(signum: int, frame: FrameType | None) -> None:
    raise SystemExit(0)


def serve(home: Path, port: int = DEFAULT_PORT) -> None:
    """Runs the daemon until it's stopped. Port 0 picks a free port, recorded in the lock."""
    running = running_daemon(home)
    if running is not None:
        raise DaemonError(
            f"a mixcompanion daemon is already running for {home} on port {running.port} "
            f"(pid {running.pid})"
        )
    sock = _bind(port)
    info = DaemonInfo(port=sock.getsockname()[1], pid=os.getpid(), version=mixcompanion.__version__)
    app = build_app(Service(ReportStore(home)))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    # uvicorn shuts down gracefully on SIGTERM or SIGINT, then raises the signal again for the
    # handler it found. These turn it into a normal exit, so the lock is removed.
    previous = {sig: signal.signal(sig, _exit_cleanly) for sig in (signal.SIGTERM, signal.SIGINT)}
    _write_lock(home, info)
    try:
        server.run(sockets=[sock])
    finally:
        _remove_lock(home)
        sock.close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
