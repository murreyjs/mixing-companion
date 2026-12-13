"""A Python stand-in for the C++ probe, for the capture receiver tests (F3 Phase 3).

It speaks the wire format in schemas/probe-protocol/v0/PROTOCOL.md through the Python frame codec,
so the receiver is tested without JUCE or Live. ``song_signal`` gives every probe the same audio at
the same song position, so aligned captures can be compared sample for sample.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from mixcompanion.contracts.generated.probe_protocol.v0.analyzer_message_schema import (
    AnalyzerMessage,
)
from mixcompanion.contracts.probe_frame import AudioFrame, JsonFrame, decode_frame, encode_frame

SCHEMA_VERSION = "0.2.0"
_NOISE_LENGTH = 1 << 16
STOPPED_BLOCKS = 4
_NOISE = np.random.default_rng(20261210).uniform(-1.0, 1.0, (_NOISE_LENGTH, 32)).astype(np.float32)


def song_signal(start: int, length: int, channels: int, delay: int = 0) -> NDArray[np.float32]:
    """Samples at song positions ``start .. start + length``, delayed by ``delay`` samples.

    The signal is fixed-seed noise indexed by song position, so it's the same for every probe.
    """
    positions = (np.arange(start, start + length) - delay) % _NOISE_LENGTH
    return np.ascontiguousarray(_NOISE[positions, :channels])


def handshake(
    probe_id: str,
    *,
    sample_rate: float = 48000.0,
    channel_count: int = 2,
    probe_tag: int | None = None,
    max_block_size: int = 512,
) -> dict[str, Any]:
    """A valid handshake message as a dict."""
    message: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "type": "handshake",
        "protocol_version": 1,
        "probe_instance_id": probe_id,
        "plugin_version": "0.1.0",
        "os": "macos",
        "format": "vst3",
        "host": "Fake Host 1.0",
        "sample_rate": sample_rate,
        "channel_count": channel_count,
        "max_block_size": max_block_size,
        "supported_modes": ["raw"],
    }
    if probe_tag is not None:
        message["probe_tag"] = probe_tag
    return message


def json_frame(message: dict[str, Any]) -> JsonFrame:
    return JsonFrame(payload=json.dumps(message).encode())


def audio_frame(
    sequence: int,
    time_in_samples: int,
    samples: NDArray[np.float32],
    *,
    is_playing: bool = True,
    tempo: float = 120.0,
    ppq: float | None = None,
) -> AudioFrame:
    """An audio frame carrying ``samples`` (frames x channels).

    ``ppq`` defaults to the position at 120 BPM and 48 kHz.
    """
    return AudioFrame(
        sequence=sequence,
        time_in_samples=time_in_samples,
        ppq_position=time_in_samples / 24000.0 if ppq is None else ppq,
        tempo=tempo,
        is_playing=is_playing,
        channel_count=samples.shape[1],
        samples=samples.astype("<f4").tobytes(),
    )


@dataclass(frozen=True)
class Segment:
    """Part of a scripted transport: blocks from ``start`` up to ``end``, then a jump.

    ``sizes`` is cycled for the block sizes. A stopped segment is ``STOPPED_BLOCKS`` blocks that all
    report ``start``, as a host does while the transport is stopped.
    """

    start: int
    end: int
    sizes: tuple[int, ...] = (128,)
    is_playing: bool = True
    tempo: float = 120.0


def script_blocks(segments: Iterable[Segment]) -> Iterator[tuple[int, int, bool, float]]:
    """Yields ``(time_in_samples, frame_count, is_playing, tempo)`` for each block."""
    for segment in segments:
        if not segment.is_playing:
            for _ in range(STOPPED_BLOCKS):
                yield segment.start, segment.sizes[0], False, segment.tempo
            continue
        position = segment.start
        index = 0
        while position < segment.end:
            size = min(segment.sizes[index % len(segment.sizes)], segment.end - position)
            yield position, size, True, segment.tempo
            position += size
            index += 1


class FakeProbe:
    """An asyncio TCP client that behaves like the probe's sender thread."""

    def __init__(
        self,
        port: int,
        *,
        probe_id: str | None = None,
        sample_rate: float = 48000.0,
        channel_count: int = 2,
        probe_tag: int | None = None,
        delay: int = 0,
    ) -> None:
        self.port = port
        self.probe_id = probe_id or str(uuid.uuid4())
        self.sample_rate = sample_rate
        self.channel_count = channel_count
        self.probe_tag = probe_tag
        self.delay = delay
        self.sequence = 0
        self.received: list[Any] = []
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def connect(self, *, send_handshake: bool = True) -> None:
        self._reader, self._writer = await asyncio.open_connection("127.0.0.1", self.port)
        if send_handshake:
            await self.send_handshake()

    async def send_handshake(self) -> None:
        await self.send_json(
            handshake(
                self.probe_id,
                sample_rate=self.sample_rate,
                channel_count=self.channel_count,
                probe_tag=self.probe_tag,
            )
        )

    async def send_json(self, message: dict[str, Any]) -> None:
        await self.send_raw(encode_frame(json_frame(message)))

    async def send_heartbeat(self, dropped_frames: int, *, armed: bool = True) -> None:
        await self.send_json(
            {
                "schema_version": SCHEMA_VERSION,
                "type": "heartbeat",
                "armed": armed,
                "dropped_frames": dropped_frames,
            }
        )

    async def send_block(
        self,
        time_in_samples: int,
        frame_count: int,
        *,
        is_playing: bool = True,
        tempo: float = 120.0,
    ) -> None:
        """Sends the song signal at ``time_in_samples`` as the next audio frame."""
        samples = song_signal(time_in_samples, frame_count, self.channel_count, self.delay)
        frame = audio_frame(
            self.sequence, time_in_samples, samples, is_playing=is_playing, tempo=tempo
        )
        self.sequence += 1
        await self.send_raw(encode_frame(frame))

    async def send_raw(self, data: bytes) -> None:
        assert self._writer is not None
        self._writer.write(data)
        await self._writer.drain()

    async def receive(self, timeout: float = 2.0) -> Any | None:
        """The next analyzer message (its pydantic model), or None when the server closes."""
        assert self._reader is not None
        try:
            prefix = await asyncio.wait_for(self._reader.readexactly(4), timeout)
        except asyncio.IncompleteReadError:
            return None
        length = int.from_bytes(prefix, "little")
        body = await asyncio.wait_for(self._reader.readexactly(length), timeout)
        frame, _ = decode_frame(prefix + body)
        assert isinstance(frame, JsonFrame)
        message = AnalyzerMessage.model_validate_json(frame.payload).root
        self.received.append(message)
        return message

    async def expect(self, message_type: str, timeout: float = 2.0) -> Any:
        """Waits for a message of ``message_type``, answering pings on the way."""
        while True:
            message = await self.receive(timeout)
            assert message is not None, f"connection closed waiting for {message_type}"
            if message.type == message_type:
                return message

    async def closed_by_server(self, timeout: float = 2.0) -> bool:
        """True once the server closes the connection."""
        assert self._reader is not None
        try:
            data = await asyncio.wait_for(self._reader.read(), timeout)
        except (ConnectionResetError, BrokenPipeError):
            return True
        return data == b"" or self._reader.at_eof()

    async def run_script(self, intro: list[Segment], loop: list[Segment] | None = None) -> None:
        """Waits for arm, streams ``intro`` then ``loop`` over and over, and stops at disarm."""
        await self.expect("arm", timeout=10.0)
        self.sequence = 0
        disarmed = asyncio.create_task(self.expect("disarm", timeout=60.0))
        try:
            await self._stream(intro, disarmed)
            while loop and not disarmed.done():
                await self._stream(loop, disarmed)
            await disarmed
        finally:
            if not disarmed.done():
                disarmed.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await disarmed

    async def _stream(self, segments: list[Segment], stop: asyncio.Task[Any]) -> None:
        for time_in_samples, size, playing, tempo in script_blocks(segments):
            if stop.done():
                return
            await self.send_block(time_in_samples, size, is_playing=playing, tempo=tempo)
            await asyncio.sleep(0)

    async def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            with contextlib.suppress(ConnectionError):
                await self._writer.wait_closed()
