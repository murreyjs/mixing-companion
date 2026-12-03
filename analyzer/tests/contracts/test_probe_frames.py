"""The Python frame codec agrees with every binary fixture (F2, probe-protocol PROTOCOL.md).

Fixtures are schemas/fixtures/{valid,invalid}/probe-protocol/v0/frame/<case>.bin, each with a
<case>.expected.json sidecar written by tools/gen_probe_fixtures.py. Valid sidecars list the decoded
frames, with floats as IEEE 754 bit patterns in hex; invalid sidecars give the error code. The C++
tests in probe/tests/contracts/ check the same fixtures.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any, cast

import pytest

from mixcompanion.contracts.generated.probe_protocol.v0.analyzer_message_schema import (
    AnalyzerMessage,
)
from mixcompanion.contracts.generated.probe_protocol.v0.probe_message_schema import ProbeMessage
from mixcompanion.contracts.probe_frame import (
    ERROR_CODES,
    AudioFrame,
    FrameError,
    JsonFrame,
    decode_stream,
    encode_frame,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FRAMES = Path("probe-protocol") / "v0" / "frame"
VALID_DIR = REPO_ROOT / "schemas" / "fixtures" / "valid" / FRAMES
INVALID_DIR = REPO_ROOT / "schemas" / "fixtures" / "invalid" / FRAMES

SPEC_ERRORS = {
    "truncated",
    "bad_length",
    "bad_magic",
    "unsupported_version",
    "unknown_frame_type",
    "reserved_bits_set",
    "bad_frame_count",
    "bad_channel_count",
}


def _cases(folder: Path) -> list[Path]:
    return sorted(folder.glob("*.bin"))


def _sidecar(case: Path) -> dict[str, Any]:
    path = case.with_name(case.name.removesuffix(".bin") + ".expected.json")
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _f64_hex(value: float) -> str:
    return struct.pack(">d", value).hex()


def _f32_hex(samples: bytes) -> list[str]:
    count = len(samples) // 4
    return [f"{bits:08x}" for bits in struct.unpack(f"<{count}I", samples)]


def _describe(frame: AudioFrame | JsonFrame) -> dict[str, Any]:
    if isinstance(frame, JsonFrame):
        return {"type": "json", "payload": frame.payload.decode("utf-8")}
    return {
        "type": "audio",
        "sequence": frame.sequence,
        "time_in_samples": frame.time_in_samples,
        "ppq_position": _f64_hex(frame.ppq_position),
        "tempo": _f64_hex(frame.tempo),
        "is_playing": frame.is_playing,
        "frame_count": frame.frame_count,
        "channel_count": frame.channel_count,
        "samples": _f32_hex(frame.samples),
    }


def test_fixtures_exist_with_sidecars() -> None:
    for folder in (VALID_DIR, INVALID_DIR):
        bins = {p.name.removesuffix(".bin") for p in folder.glob("*.bin")}
        sidecars = {p.name.removesuffix(".expected.json") for p in folder.glob("*.expected.json")}
        assert bins, f"no fixtures in {folder}"
        assert bins == sidecars


def test_error_codes_match_the_spec() -> None:
    assert set(ERROR_CODES) == SPEC_ERRORS
    used = {_sidecar(case)["error"] for case in _cases(INVALID_DIR)}
    assert used == SPEC_ERRORS, "every error code has an invalid fixture"


@pytest.mark.parametrize("case", _cases(VALID_DIR), ids=lambda p: p.name)
def test_valid_stream_decodes_to_sidecar(case: Path) -> None:
    frames = decode_stream(case.read_bytes())
    assert [_describe(f) for f in frames] == _sidecar(case)["frames"]


@pytest.mark.parametrize("case", _cases(VALID_DIR), ids=lambda p: p.name)
def test_valid_stream_round_trips_bit_exact(case: Path) -> None:
    data = case.read_bytes()
    assert b"".join(encode_frame(f) for f in decode_stream(data)) == data


@pytest.mark.parametrize("case", _cases(VALID_DIR), ids=lambda p: p.name)
def test_json_payloads_are_valid_messages(case: Path) -> None:
    for frame in decode_stream(case.read_bytes()):
        if isinstance(frame, JsonFrame):
            text = frame.payload.decode("utf-8")
            message_type = cast(dict[str, Any], json.loads(text))["type"]
            if message_type in {"arm", "disarm", "ping"}:
                AnalyzerMessage.model_validate_json(text)
            else:
                ProbeMessage.model_validate_json(text)


@pytest.mark.parametrize("case", _cases(INVALID_DIR), ids=lambda p: p.name)
def test_invalid_stream_reports_sidecar_error(case: Path) -> None:
    with pytest.raises(FrameError) as caught:
        decode_stream(case.read_bytes())
    assert caught.value.code == _sidecar(case)["error"]


def _audio(**overrides: Any) -> AudioFrame:
    fields: dict[str, Any] = {
        "sequence": 0,
        "time_in_samples": 0,
        "ppq_position": 0.0,
        "tempo": 120.0,
        "is_playing": True,
        "channel_count": 2,
        "samples": bytes(16),
    }
    fields.update(overrides)
    return AudioFrame(**fields)


@pytest.mark.parametrize(
    ("frame", "code"),
    [
        (_audio(samples=b""), "bad_frame_count"),
        (_audio(channel_count=0, samples=b""), "bad_channel_count"),
        (_audio(channel_count=33, samples=bytes(4 * 33)), "bad_channel_count"),
        (_audio(samples=bytes(15)), "bad_length"),
        (_audio(channel_count=2, samples=bytes(12)), "bad_length"),
        (JsonFrame(payload=b""), "bad_length"),
    ],
    ids=[
        "no-samples",
        "zero-channels",
        "33-channels",
        "partial-sample",
        "partial-frame",
        "empty-json",
    ],
)
def test_encoder_refuses_frames_the_decoder_would_reject(
    frame: AudioFrame | JsonFrame, code: str
) -> None:
    with pytest.raises(FrameError) as caught:
        encode_frame(frame)
    assert caught.value.code == code


def test_empty_stream_has_no_frames() -> None:
    assert decode_stream(b"") == []
