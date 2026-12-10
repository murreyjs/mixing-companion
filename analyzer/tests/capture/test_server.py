"""The capture server against fake probes (F3 Phase 3, capture/server.py; goals REQ-6)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable

import pytest
from fake_probe import FakeProbe

from mixcompanion.capture.server import DEFAULT_PORT, CaptureServer, Rejection
from mixcompanion.contracts.generated.probe_protocol.v0.arm_schema import ArmMessage, Mode
from mixcompanion.contracts.generated.probe_protocol.v0.reassign_id_schema import (
    ReassignIdMessage,
)
from mixcompanion.contracts.probe_frame import AudioFrame, encode_frame

Scenario = Callable[[CaptureServer], Awaitable[None]]


def run(scenario: Scenario) -> None:
    """Runs ``scenario`` against a server on an ephemeral loopback port."""

    async def main() -> None:
        async with CaptureServer(port=0) as server:
            await asyncio.wait_for(scenario(server), 10.0)

    asyncio.run(main())


def test_default_port_and_loopback_only() -> None:
    assert DEFAULT_PORT == 47800
    server = CaptureServer()
    assert server.host == "127.0.0.1"


def test_binds_an_ephemeral_port() -> None:
    async def scenario(server: CaptureServer) -> None:
        assert server.port > 0

    run(scenario)


def test_handshake_registers_the_probe() -> None:
    async def scenario(server: CaptureServer) -> None:
        probe = FakeProbe(server.port, probe_tag=7)
        await probe.connect()
        await server.wait_until(lambda: probe.probe_id in server.probes, 2.0)
        session = server.probes[probe.probe_id]
        assert session.connected
        assert session.handshake is not None
        assert session.handshake.probe_tag == 7
        assert server.connected_probes() == {probe.probe_id: session}
        await probe.close()
        await server.wait_until(lambda: not session.connected, 2.0)
        assert server.connected_probes() == {}

    run(scenario)


def test_audio_before_handshake_drops_the_connection(caplog: pytest.LogCaptureFixture) -> None:
    async def scenario(server: CaptureServer) -> None:
        probe = FakeProbe(server.port)
        await probe.connect(send_handshake=False)
        frame = AudioFrame(
            sequence=0,
            time_in_samples=0,
            ppq_position=0.0,
            tempo=120.0,
            is_playing=True,
            channel_count=1,
            samples=b"\0\0\0\0",
        )
        await probe.send_raw(encode_frame(frame))
        assert await probe.closed_by_server()
        await server.wait_until(lambda: len(server.rejections) == 1, 2.0)
        assert server.rejections[0].code == "handshake_required"
        assert server.probes == {}

    with caplog.at_level(logging.WARNING, logger="mixcompanion.capture"):
        run(scenario)
    assert "handshake_required" in caplog.text


def test_invalid_frame_drops_the_connection(caplog: pytest.LogCaptureFixture) -> None:
    async def scenario(server: CaptureServer) -> None:
        probe = FakeProbe(server.port)
        await probe.connect()
        await server.wait_until(lambda: probe.probe_id in server.probes, 2.0)
        await probe.send_raw(b"\x08\0\0\0XXXX\x01\0\x01\0")
        assert await probe.closed_by_server()
        await server.wait_until(lambda: not server.probes[probe.probe_id].connected, 2.0)
        assert [r.code for r in server.rejections] == ["bad_magic"]
        assert isinstance(server.rejections[0], Rejection)
        assert server.rejections[0].probe_id == probe.probe_id

    with caplog.at_level(logging.WARNING, logger="mixcompanion.capture"):
        run(scenario)
    assert "bad_magic" in caplog.text


def test_invalid_message_drops_the_connection() -> None:
    async def scenario(server: CaptureServer) -> None:
        probe = FakeProbe(server.port)
        await probe.connect(send_handshake=False)
        await probe.send_json({"type": "hello"})
        assert await probe.closed_by_server()
        await server.wait_until(lambda: len(server.rejections) == 1, 2.0)
        assert server.rejections[0].code == "invalid_message"
        assert server.rejections[0].probe_id is None

    run(scenario)


def test_uuid_clash_sends_reassign_id_to_the_second_probe() -> None:
    async def scenario(server: CaptureServer) -> None:
        shared = str(uuid.uuid4())
        first = FakeProbe(server.port, probe_id=shared)
        await first.connect()
        await server.wait_until(lambda: shared in server.probes, 2.0)
        second = FakeProbe(server.port, probe_id=shared)
        await second.connect()
        message = await second.receive()
        assert isinstance(message, ReassignIdMessage)
        assert message.schema_version.startswith("0.")
        assert server.probes[shared].connected
        assert len(server.probes) == 1

        second.probe_id = str(uuid.uuid4())  # the probe makes a new UUID and handshakes again
        await second.send_handshake()
        await server.wait_until(lambda: second.probe_id in server.probes, 2.0)
        assert set(server.probes) == {shared, second.probe_id}
        assert first.received == []

    run(scenario)


def test_a_reconnecting_probe_is_not_a_clash() -> None:
    async def scenario(server: CaptureServer) -> None:
        probe_id = str(uuid.uuid4())
        before = FakeProbe(server.port, probe_id=probe_id)
        await before.connect()
        await server.wait_until(lambda: probe_id in server.probes, 2.0)
        await before.close()
        await server.wait_until(lambda: not server.probes[probe_id].connected, 2.0)

        after = FakeProbe(server.port, probe_id=probe_id)
        await after.connect()
        await server.wait_until(lambda: server.probes[probe_id].connected, 2.0)
        await server.arm_all()
        assert isinstance(await after.receive(), ArmMessage)

    run(scenario)


def test_tag_collisions_are_reported() -> None:
    async def scenario(server: CaptureServer) -> None:
        probes = [FakeProbe(server.port, probe_tag=tag) for tag in (5, 5, 6)]
        for probe in probes:
            await probe.connect()
        await server.wait_until(lambda: len(server.probes) == 3, 2.0)
        assert server.tag_collisions() == {5: sorted([probes[0].probe_id, probes[1].probe_id])}

    run(scenario)


def test_arm_and_disarm_reach_every_connected_probe() -> None:
    async def scenario(server: CaptureServer) -> None:
        probes = [FakeProbe(server.port) for _ in range(3)]
        for probe in probes:
            await probe.connect()
        await server.wait_until(lambda: len(server.probes) == 3, 2.0)

        await server.arm_all()
        for probe in probes:
            message = await probe.receive()
            assert isinstance(message, ArmMessage)
            assert message.mode == Mode.raw
            assert server.probes[probe.probe_id].armed

        await server.disarm_all()
        for probe in probes:
            message = await probe.receive()
            assert message is not None
            assert message.type == "disarm"
            assert not server.probes[probe.probe_id].armed

    run(scenario)


def test_frames_and_heartbeats_are_recorded() -> None:
    async def scenario(server: CaptureServer) -> None:
        probe = FakeProbe(server.port, channel_count=1)
        await probe.connect()
        await server.wait_until(lambda: probe.probe_id in server.probes, 2.0)
        await server.arm_all()
        await probe.expect("arm")
        session = server.probes[probe.probe_id]
        await probe.send_block(0, 64)
        probe.sequence = 3  # frames 1 and 2 lost
        await probe.send_block(64, 64)
        await probe.send_heartbeat(4)
        await server.wait_until(lambda: session.heartbeats == 1, 2.0)
        assert [b.time_in_samples for b in session.blocks] == [0, 64]
        assert [(g.expected, g.received) for g in session.sequence_gaps] == [(1, 3)]
        assert session.dropped_frames == 4

    run(scenario)


def test_wait_until_times_out() -> None:
    async def scenario(server: CaptureServer) -> None:
        with pytest.raises(TimeoutError):
            await server.wait_until(lambda: False, 0.05)

    run(scenario)
