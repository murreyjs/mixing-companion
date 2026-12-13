"""The capture server: probes connect here and stream audio (F3; goals REQ-6, Decisions 1-3).

The analyzer listens on loopback TCP, by default ``127.0.0.1:47800``, and every probe connects as a
client. Each connection gets a :class:`~mixcompanion.capture.session.ProbeSession`. A probe is
registered under its instance UUID once it handshakes. If the UUID is already taken by a
connected probe (a duplicated probe brings its source's saved state), the newcomer is sent
``reassign_id`` and stays unregistered until it handshakes with a new UUID.

A frame that breaks PROTOCOL.md or a message that breaks the contracts drops that connection;
the reason is logged and kept in :attr:`CaptureServer.rejections`.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Self

from pydantic import BaseModel

from mixcompanion.capture.session import ProbeSession, ProtocolError
from mixcompanion.capture.stream import encode_message, read_frame
from mixcompanion.contracts.generated.probe_protocol.v0.arm_schema import ArmMessage, Mode
from mixcompanion.contracts.generated.probe_protocol.v0.disarm_schema import DisarmMessage
from mixcompanion.contracts.generated.probe_protocol.v0.handshake_schema import HandshakeMessage
from mixcompanion.contracts.generated.probe_protocol.v0.reassign_id_schema import (
    ReassignIdMessage,
)
from mixcompanion.contracts.probe_frame import FrameError

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 47800
SCHEMA_VERSION = "0.2.0"

log = logging.getLogger("mixcompanion.capture")


@dataclass(frozen=True)
class Rejection:
    """A connection the server dropped. ``code`` is a frame or protocol error code."""

    peer: str
    code: str
    probe_id: str | None
    detail: str = ""


class CaptureServer:
    """Accepts any number of probes and keeps one session per probe.

    Use as ``async with CaptureServer(port=...) as server``. ``port=0`` binds an ephemeral port,
    readable from :attr:`port` once started.
    """

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
        self.host = host
        self._requested_port = port
        self.probes: dict[str, ProbeSession] = {}
        """Registered probes by instance UUID, including ones that have since disconnected."""
        self.rejections: list[Rejection] = []
        self._writers: dict[ProbeSession, asyncio.StreamWriter] = {}
        self._server: asyncio.Server | None = None
        self._changed = asyncio.Condition()

    async def __aenter__(self) -> Self:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    @property
    def port(self) -> int:
        """The bound port once started, else the requested one."""
        if self._server is None or not self._server.sockets:
            return self._requested_port
        return int(self._server.sockets[0].getsockname()[1])

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, self.host, self._requested_port)
        log.info("capture server listening on %s:%d", self.host, self.port)

    async def close(self) -> None:
        if self._server is None:
            return
        self._server.close()
        for writer in list(self._writers.values()):
            writer.close()
        await self._server.wait_closed()
        self._server = None

    def connected_probes(self) -> dict[str, ProbeSession]:
        """Registered probes that are still connected."""
        return {probe_id: s for probe_id, s in self.probes.items() if s.connected}

    def tag_collisions(self) -> dict[int, list[str]]:
        """Probe tags shared by more than one connected probe, with the probes' UUIDs."""
        by_tag: dict[int, list[str]] = {}
        for probe_id, session in self.connected_probes().items():
            tag = session.handshake.probe_tag if session.handshake else None
            if tag is not None:
                by_tag.setdefault(tag, []).append(probe_id)
        return {tag: sorted(ids) for tag, ids in by_tag.items() if len(ids) > 1}

    async def arm_all(self) -> None:
        """Arms every connected probe in raw mode."""
        for session in self.connected_probes().values():
            session.arm()  # before sending, so the first frames are kept
            await self._send(
                session, ArmMessage(schema_version=SCHEMA_VERSION, type="arm", mode=Mode.raw)
            )

    async def disarm_all(self) -> None:
        """Disarms every connected probe."""
        for session in self.connected_probes().values():
            session.disarm()
            await self._send(session, DisarmMessage(schema_version=SCHEMA_VERSION, type="disarm"))

    async def wait_until(self, predicate: Callable[[], bool], timeout: float) -> None:
        """Waits until ``predicate()`` holds; it's rechecked after every received frame.

        Raises TimeoutError after ``timeout`` seconds.
        """
        async with asyncio.timeout(timeout), self._changed:
            await self._changed.wait_for(predicate)

    async def _notify(self) -> None:
        async with self._changed:
            self._changed.notify_all()

    async def _send(self, session: ProbeSession, message: BaseModel) -> None:
        writer = self._writers.get(session)
        if writer is None:
            return
        writer.write(encode_message(message))
        with contextlib.suppress(ConnectionError):
            await writer.drain()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = str(writer.get_extra_info("peername"))
        sock = writer.get_extra_info("socket")
        if sock is not None:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        session = ProbeSession()
        self._writers[session] = writer
        try:
            while (frame := await read_frame(reader)) is not None:
                if isinstance(session.on_frame(frame), HandshakeMessage):
                    await self._register(session)
                await self._notify()
        except (FrameError, ProtocolError) as error:
            self.rejections.append(Rejection(peer, error.code, session.probe_id, str(error)))
            log.warning("dropping probe %s (%s): %s", session.probe_id or peer, error.code, error)
        except ConnectionError as error:
            log.info("probe %s disconnected: %s", session.probe_id or peer, error)
        finally:
            session.connected = False
            del self._writers[session]
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()
            await self._notify()

    async def _register(self, session: ProbeSession) -> None:
        probe_id = session.probe_id
        assert probe_id is not None
        for key in [k for k, s in self.probes.items() if s is session and k != probe_id]:
            del self.probes[key]  # the probe changed its UUID
        holder = self.probes.get(probe_id)
        if holder is not None and holder is not session and holder.connected:
            log.warning("probe UUID %s already connected; sending reassign_id", probe_id)
            await self._send(
                session, ReassignIdMessage(schema_version=SCHEMA_VERSION, type="reassign_id")
            )
            return
        self.probes[probe_id] = session
        for tag, ids in self.tag_collisions().items():
            if probe_id in ids:
                log.warning("probes %s share Probe ID tag %d", ", ".join(ids), tag)
