"""Reading and writing frames on asyncio streams (F3 Phase 3, capture/stream.py)."""

from __future__ import annotations

import asyncio
import json
import struct

import pytest

from mixcompanion.capture.stream import encode_message, read_frame
from mixcompanion.contracts.generated.probe_protocol.v0.arm_schema import ArmMessage, Mode
from mixcompanion.contracts.probe_frame import (
    MAX_LENGTH,
    AudioFrame,
    FrameError,
    JsonFrame,
    decode_frame,
    encode_frame,
)

AUDIO = AudioFrame(
    sequence=7,
    time_in_samples=-64,
    ppq_position=0.5,
    tempo=120.0,
    is_playing=True,
    channel_count=2,
    samples=struct.pack("<4f", 0.1, -0.2, 0.3, -0.4),
)
JSON = JsonFrame(payload=b'{"type":"pong"}')


def _reader(data: bytes, *, eof: bool = True) -> asyncio.StreamReader:
    reader = asyncio.StreamReader()
    reader.feed_data(data)
    if eof:
        reader.feed_eof()
    return reader


async def _read_one(data: bytes) -> object:
    """Reads one frame from ``data``. The reader is built inside the running event loop."""
    return await read_frame(_reader(data))


async def _read_all(reader: asyncio.StreamReader) -> list[object]:
    frames: list[object] = []
    while (frame := await read_frame(reader)) is not None:
        frames.append(frame)
    return frames


def test_reads_frames_in_order_then_none_at_clean_eof() -> None:
    async def scenario() -> list[object]:
        return await _read_all(_reader(encode_frame(JSON) + encode_frame(AUDIO)))

    assert asyncio.run(scenario()) == [JSON, AUDIO]


def test_empty_stream_is_clean_eof() -> None:
    assert asyncio.run(_read_one(b"")) is None


@pytest.mark.parametrize("cut", [2, 4, 20])
def test_eof_inside_a_frame_is_truncated(cut: int) -> None:
    data = encode_frame(AUDIO)[:cut]
    with pytest.raises(FrameError) as error:
        asyncio.run(_read_one(data))
    assert error.value.code == "truncated"


@pytest.mark.parametrize("length", [0, 7, MAX_LENGTH + 1, 0xFFFFFFFF])
def test_bad_length_is_rejected_before_waiting_for_the_body(length: int) -> None:
    async def scenario() -> None:
        # No EOF: a reader that waited for the body would hang until the timeout.
        reader = _reader(struct.pack("<I", length), eof=False)
        await asyncio.wait_for(read_frame(reader), 1.0)

    with pytest.raises(FrameError) as error:
        asyncio.run(scenario())
    assert error.value.code == "bad_length"


def test_frame_errors_after_the_prefix_come_from_the_codec() -> None:
    data = bytearray(encode_frame(JSON))
    data[4:8] = b"XXXX"
    with pytest.raises(FrameError) as error:
        asyncio.run(_read_one(bytes(data)))
    assert error.value.code == "bad_magic"


def test_encode_message_is_a_json_frame_without_null_fields() -> None:
    data = encode_message(ArmMessage(schema_version="0.2.0", type="arm", mode=Mode.raw))
    frame, end = decode_frame(data)
    assert end == len(data)
    assert isinstance(frame, JsonFrame)
    assert json.loads(frame.payload) == {"schema_version": "0.2.0", "type": "arm", "mode": "raw"}
