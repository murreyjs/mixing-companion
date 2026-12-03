"""Probe frame codec: the binary stream in schemas/probe-protocol/v0/PROTOCOL.md (F2).

``decode_stream`` turns bytes into frames and ``encode_frame`` turns a frame back into bytes. Both
follow PROTOCOL.md exactly, including its error order, and raise :class:`FrameError` with the
spec's error code. Audio samples stay as raw little-endian float32 bytes, so NaN payloads and other
special values pass through bit for bit. ``probe/src/Protocol.h`` is the C++ twin; the fixtures in
``schemas/fixtures/*/probe-protocol/v0/frame/`` keep the two in step.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

MAGIC = b"MCPF"
VERSION = 1
TYPE_JSON = 1
TYPE_AUDIO = 2
MAX_LENGTH = 16 * 1024 * 1024
MAX_CHANNELS = 32

_PREFIX = struct.Struct("<I")
_COMMON = struct.Struct("<4sHBB")  # magic, version, frame_type, flags
_AUDIO = struct.Struct("<QqddIHBB")  # sequence .. reserved
_COMMON_SIZE = _COMMON.size  # 8: smallest legal length
_AUDIO_BODY_OFFSET = _COMMON_SIZE + _AUDIO.size  # 48: samples start here, after the prefix

ERROR_CODES = (
    "truncated",
    "bad_length",
    "bad_magic",
    "unsupported_version",
    "unknown_frame_type",
    "reserved_bits_set",
    "bad_frame_count",
    "bad_channel_count",
)


class FrameError(ValueError):
    """A frame breaks PROTOCOL.md. ``code`` is one of :data:`ERROR_CODES`."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True)
class JsonFrame:
    """A JSON message frame. ``payload`` is the UTF-8 document, not parsed here."""

    payload: bytes


@dataclass(frozen=True)
class AudioFrame:
    """One block of interleaved audio from a probe.

    ``samples`` is ``frame_count * channel_count`` little-endian float32 values as raw bytes.
    """

    sequence: int
    time_in_samples: int
    ppq_position: float
    tempo: float
    is_playing: bool
    channel_count: int
    samples: bytes

    @property
    def frame_count(self) -> int:
        """Samples per channel."""
        if self.channel_count == 0:
            return 0
        return len(self.samples) // (4 * self.channel_count)


Frame = AudioFrame | JsonFrame


def decode_stream(data: bytes) -> list[Frame]:
    """Decodes every frame in ``data``. Raises FrameError on the first bad frame."""
    frames: list[Frame] = []
    offset = 0
    while offset < len(data):
        frame, offset = decode_frame(data, offset)
        frames.append(frame)
    return frames


def decode_frame(data: bytes, offset: int = 0) -> tuple[Frame, int]:
    """Decodes the frame at ``offset``. Returns it and the offset just past it."""
    if len(data) - offset < _PREFIX.size:
        raise FrameError("truncated", "length prefix incomplete")
    (length,) = _PREFIX.unpack_from(data, offset)
    if length < _COMMON_SIZE or length > MAX_LENGTH:
        raise FrameError("bad_length", f"length {length}")
    start = offset + _PREFIX.size
    end = start + length
    if end > len(data):
        raise FrameError("truncated", f"needs {length} bytes, has {len(data) - start}")

    magic, version, frame_type, flags = _COMMON.unpack_from(data, start)
    if magic != MAGIC:
        raise FrameError("bad_magic", repr(magic))
    if version != VERSION:
        raise FrameError("unsupported_version", str(version))
    if frame_type not in (TYPE_JSON, TYPE_AUDIO):
        raise FrameError("unknown_frame_type", str(frame_type))
    if flags != 0:
        raise FrameError("reserved_bits_set", f"flags {flags}")

    if frame_type == TYPE_JSON:
        if length == _COMMON_SIZE:
            raise FrameError("bad_length", "empty JSON body")
        return JsonFrame(payload=bytes(data[start + _COMMON_SIZE : end])), end

    if length < _AUDIO_BODY_OFFSET:
        raise FrameError("bad_length", "shorter than the audio header")
    (sequence, time_in_samples, ppq, tempo, frame_count, channels, is_playing, reserved) = (
        _AUDIO.unpack_from(data, start + _COMMON_SIZE)
    )
    if reserved != 0 or is_playing > 1:
        raise FrameError("reserved_bits_set", f"is_playing {is_playing}, reserved {reserved}")
    if frame_count == 0:
        raise FrameError("bad_frame_count", "frame_count is 0")
    _check_channels(channels)
    if length != _AUDIO_BODY_OFFSET + 4 * frame_count * channels:
        raise FrameError("bad_length", f"length {length} for {frame_count}x{channels} samples")
    frame = AudioFrame(
        sequence=sequence,
        time_in_samples=time_in_samples,
        ppq_position=ppq,
        tempo=tempo,
        is_playing=bool(is_playing),
        channel_count=channels,
        samples=bytes(data[start + _AUDIO_BODY_OFFSET : end]),
    )
    return frame, end


def encode_frame(frame: Frame) -> bytes:
    """Encodes one frame. Raises FrameError for a frame the decoder would reject."""
    if isinstance(frame, JsonFrame):
        if not frame.payload:
            raise FrameError("bad_length", "empty JSON body")
        return _wrap(TYPE_JSON, frame.payload)

    # frame_count is derived from channel_count, so the encoder checks channels first.
    channels = frame.channel_count
    _check_channels(channels)
    if len(frame.samples) % (4 * channels) != 0:
        raise FrameError("bad_length", "samples aren't whole frames")
    if frame.frame_count == 0:
        raise FrameError("bad_frame_count", "no samples")
    header = _AUDIO.pack(
        frame.sequence,
        frame.time_in_samples,
        frame.ppq_position,
        frame.tempo,
        frame.frame_count,
        channels,
        1 if frame.is_playing else 0,
        0,
    )
    return _wrap(TYPE_AUDIO, header + frame.samples)


def _check_channels(channels: int) -> None:
    if not 1 <= channels <= MAX_CHANNELS:
        raise FrameError("bad_channel_count", str(channels))


def _wrap(frame_type: int, body: bytes) -> bytes:
    content = _COMMON.pack(MAGIC, VERSION, frame_type, 0) + body
    if len(content) > MAX_LENGTH:
        raise FrameError("bad_length", f"length {len(content)}")
    return _PREFIX.pack(len(content)) + content
