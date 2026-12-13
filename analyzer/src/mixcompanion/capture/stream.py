"""Probe frames on asyncio streams (F3).

``read_frame`` reads one length-prefixed frame from a probe connection and ``encode_message`` turns
an analyzer message into a JSON frame. The byte layout and error codes are
schemas/probe-protocol/v0/PROTOCOL.md, through :mod:`mixcompanion.contracts.probe_frame`.
"""

from __future__ import annotations

import asyncio
import struct

from pydantic import BaseModel

from mixcompanion.contracts.probe_frame import (
    MAX_LENGTH,
    Frame,
    FrameError,
    JsonFrame,
    decode_frame,
    encode_frame,
)

_PREFIX = struct.Struct("<I")
_MIN_LENGTH = 8


async def read_frame(reader: asyncio.StreamReader) -> Frame | None:
    """Reads the next frame, or returns None when the stream ends cleanly between frames.

    Raises FrameError for a bad frame, including ``truncated`` when the stream ends inside one.
    The length is range-checked before the body is awaited, so a corrupt prefix can't make the
    reader wait for or buffer up to 4 GiB.
    """
    try:
        prefix = await reader.readexactly(_PREFIX.size)
    except asyncio.IncompleteReadError as error:
        if not error.partial:
            return None
        raise FrameError("truncated", "length prefix incomplete") from error
    (length,) = _PREFIX.unpack(prefix)
    if length < _MIN_LENGTH or length > MAX_LENGTH:
        raise FrameError("bad_length", f"length {length}")
    try:
        body = await reader.readexactly(length)
    except asyncio.IncompleteReadError as error:
        raise FrameError("truncated", f"needs {length} bytes") from error
    frame, _ = decode_frame(prefix + body)
    return frame


def encode_message(message: BaseModel) -> bytes:
    """Encodes an analyzer message as a JSON frame, leaving out fields that are None."""
    payload = message.model_dump_json(exclude_none=True).encode()
    return encode_frame(JsonFrame(payload=payload))
