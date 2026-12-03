"""Writes the probe-protocol binary frame fixtures (F2 Phase 4).

Each fixture is a .bin byte stream plus a .expected.json sidecar, in
schemas/fixtures/{valid,invalid}/probe-protocol/v0/frame/. The layout is
schemas/probe-protocol/v0/PROTOCOL.md. This script packs bytes itself, independent of the Python
and C++ codecs it tests.

Valid sidecars list every decoded frame. Floats are written as their IEEE 754 bit patterns in hex
(f32: 8 digits, f64: 16 digits) so NaN payloads, signed zeros and denormals compare exactly.
Invalid sidecars give the decode error code.

Usage:
  python3 tools/gen_probe_fixtures.py           write the fixtures
  python3 tools/gen_probe_fixtures.py --check   fail if the committed fixtures differ

Standard library only.
"""

from __future__ import annotations

import json
import struct
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAGIC = b"MCPF"
VERSION = 1
TYPE_JSON = 1
TYPE_AUDIO = 2
REL_DIR = Path("probe-protocol") / "v0" / "frame"

UUID = "6f1c2a7e-3b9d-4e8f-a2c4-5d6e7f8a9b0c"
HANDSHAKE = json.dumps(
    {
        "schema_version": "0.1.0",
        "type": "handshake",
        "protocol_version": 1,
        "probe_instance_id": UUID,
        "plugin_version": "0.1.0",
        "os": "macos",
        "format": "vst3",
        "host": "Ableton Live 11.3.43",
        "sample_rate": 48000,
        "channel_count": 2,
        "max_block_size": 512,
        "supported_modes": ["raw"],
    },
    separators=(",", ":"),
)
HEARTBEAT = json.dumps(
    {
        "schema_version": "0.1.0",
        "type": "heartbeat",
        "armed": True,
        "dropped_frames": 3,
        "last_sequence": 41,
    },
    separators=(",", ":"),
)


@dataclass
class Audio:
    sequence: int
    time_in_samples: int
    ppq_bits: int
    tempo_bits: int
    is_playing: int
    channel_count: int
    samples: list[int]  # f32 bit patterns, interleaved
    frame_count: int | None = None  # defaults to len(samples) // channel_count
    reserved: int = 0
    flags: int = 0
    magic: bytes = MAGIC
    version: int = VERSION
    frame_type: int = TYPE_AUDIO
    length: int | None = None  # override the computed length prefix

    def encode(self) -> bytes:
        frames = (
            self.frame_count
            if self.frame_count is not None
            else len(self.samples) // max(self.channel_count, 1)
        )
        body = struct.pack(
            "<QqQQIHBB",
            self.sequence,
            self.time_in_samples,
            self.ppq_bits,
            self.tempo_bits,
            frames,
            self.channel_count,
            self.is_playing,
            self.reserved,
        ) + b"".join(struct.pack("<I", s) for s in self.samples)
        return _frame(self.magic, self.version, self.frame_type, self.flags, body, self.length)

    def expected(self) -> dict[str, Any]:
        return {
            "type": "audio",
            "sequence": self.sequence,
            "time_in_samples": self.time_in_samples,
            "ppq_position": f"{self.ppq_bits:016x}",
            "tempo": f"{self.tempo_bits:016x}",
            "is_playing": bool(self.is_playing),
            "frame_count": len(self.samples) // self.channel_count,
            "channel_count": self.channel_count,
            "samples": [f"{s:08x}" for s in self.samples],
        }


@dataclass
class Json:
    payload: str
    flags: int = 0
    frame_type: int = TYPE_JSON

    def encode(self) -> bytes:
        return _frame(MAGIC, VERSION, self.frame_type, self.flags, self.payload.encode(), None)

    def expected(self) -> dict[str, Any]:
        return {"type": "json", "payload": self.payload}


@dataclass
class Case:
    name: str
    description: str
    frames: list[Audio | Json] = field(default_factory=list[Audio | Json])
    raw: bytes | None = None  # bytes written as-is (invalid cases)
    error: str | None = None


def _frame(
    magic: bytes, version: int, frame_type: int, flags: int, body: bytes, length: int | None
) -> bytes:
    content = magic + struct.pack("<HBB", version, frame_type, flags) + body
    return struct.pack("<I", len(content) if length is None else length) + content


def _f64(value: float) -> int:
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def _f32(value: float) -> int:
    return struct.unpack("<I", struct.pack("<f", value))[0]


def _stereo(n: int, start: float = 0.0) -> list[int]:
    out: list[int] = []
    for i in range(n):
        left = start + i / 8
        out += [_f32(left), _f32(-left / 2)]
    return out


def _audio(**overrides: Any) -> Audio:
    base: dict[str, Any] = {
        "sequence": 7,
        "time_in_samples": 1_536_000,
        "ppq_bits": _f64(128.0),
        "tempo_bits": _f64(120.0),
        "is_playing": 1,
        "channel_count": 2,
        "samples": _stereo(4),
    }
    base.update(overrides)
    return Audio(**base)


SPECIAL = [
    0x80000000,  # -0.0
    0x00000001,  # smallest denormal
    0x7F800000,  # +inf
    0xFF800000,  # -inf
    0x7FC00001,  # quiet NaN with payload
    0x7F800001,  # signaling NaN
    0x7F7FFFFF,  # largest finite
    0x00800000,  # smallest normal
]


def cases() -> tuple[list[Case], list[Case]]:
    valid = [
        Case("stereo-playing", "Stereo block while playing.", [_audio()]),
        Case(
            "mono-stopped",
            "Mono block with the transport stopped at the start.",
            [
                _audio(
                    sequence=0,
                    time_in_samples=0,
                    ppq_bits=_f64(0.0),
                    tempo_bits=_f64(124.5),
                    is_playing=0,
                    channel_count=1,
                    samples=[_f32(0.25), _f32(-0.5), _f32(1.0)],
                )
            ],
        ),
        Case(
            "pre-roll",
            "Negative song position during pre-roll.",
            [_audio(sequence=1, time_in_samples=-480, ppq_bits=_f64(-0.25), samples=_stereo(2))],
        ),
        Case(
            "special-floats",
            "Signed zero, denormal, infinities, NaN payloads and extremes copied bit for bit.",
            [
                _audio(
                    sequence=2, ppq_bits=_f64(-0.0), tempo_bits=0x7FF8000000000001, samples=SPECIAL
                )
            ],
        ),
        Case("json-handshake", "A JSON frame carrying the handshake.", [Json(HANDSHAKE)]),
        Case(
            "stream",
            "Several frames back to back: audio, heartbeat, audio.",
            [
                _audio(sequence=40, samples=_stereo(3)),
                Json(HEARTBEAT),
                _audio(sequence=41, time_in_samples=1_536_003, samples=_stereo(3, 1.0)),
            ],
        ),
    ]

    ok = _audio().encode()
    invalid = [
        Case(
            "truncated-prefix", "Only 3 bytes of the length prefix.", raw=ok[:3], error="truncated"
        ),
        Case(
            "truncated-body",
            "The prefix announces more bytes than follow.",
            raw=ok[:30],
            error="truncated",
        ),
        Case(
            "stream-trailing-bytes",
            "A good frame followed by 2 stray bytes.",
            raw=ok + b"\x10\x00",
            error="truncated",
        ),
        Case(
            "length-below-header",
            "length 4 is shorter than the common header.",
            raw=struct.pack("<I", 4) + MAGIC,
            error="bad_length",
        ),
        Case(
            "length-above-limit",
            "length above 16 MiB is rejected before the body arrives.",
            raw=struct.pack("<I", 16 * 1024 * 1024 + 1) + MAGIC + struct.pack("<HBB", 1, 2, 0),
            error="bad_length",
        ),
        Case("bad-magic", "magic is MCPX.", raw=_audio(magic=b"MCPX").encode(), error="bad_magic"),
        Case(
            "version-2",
            "Frame version 2.",
            raw=_audio(version=2).encode(),
            error="unsupported_version",
        ),
        Case(
            "feature-frame",
            "Frame type 3 is reserved until F11.",
            raw=_audio(frame_type=3).encode(),
            error="unknown_frame_type",
        ),
        Case("flags-set", "flags is 1.", raw=_audio(flags=1).encode(), error="reserved_bits_set"),
        Case(
            "reserved-byte-set",
            "The audio reserved byte is 1.",
            raw=_audio(reserved=1).encode(),
            error="reserved_bits_set",
        ),
        Case(
            "is-playing-2",
            "is_playing is 2.",
            raw=_audio(is_playing=2).encode(),
            error="reserved_bits_set",
        ),
        Case(
            "audio-header-short",
            "An audio frame too short for its 40-byte header.",
            raw=Json("x" * 20, frame_type=TYPE_AUDIO).encode(),
            error="bad_length",
        ),
        Case(
            "zero-frames",
            "frame_count is 0.",
            raw=_audio(samples=[], frame_count=0).encode(),
            error="bad_frame_count",
        ),
        Case(
            "zero-channels",
            "channel_count is 0.",
            raw=_audio(channel_count=0, samples=[], frame_count=1).encode(),
            error="bad_channel_count",
        ),
        Case(
            "too-many-channels",
            "channel_count is 33.",
            raw=_audio(channel_count=33, samples=[0] * 33).encode(),
            error="bad_channel_count",
        ),
        Case(
            "sample-count-mismatch",
            "length doesn't match frame_count * channel_count (one sample missing).",
            raw=_audio(samples=_stereo(4)[:-1], frame_count=4).encode(),
            error="bad_length",
        ),
        Case(
            "empty-json",
            "A JSON frame with an empty body.",
            raw=Json("").encode(),
            error="bad_length",
        ),
    ]
    return valid, invalid


def write(fixtures_root: Path) -> None:
    valid, invalid = cases()
    for kind, group in (("valid", valid), ("invalid", invalid)):
        folder = fixtures_root / kind / REL_DIR
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.iterdir():
            old.unlink()
        for case in group:
            data = case.raw if case.raw is not None else b"".join(f.encode() for f in case.frames)
            sidecar: dict[str, Any] = {"description": case.description}
            if case.error is not None:
                sidecar["error"] = case.error
            else:
                sidecar["frames"] = [f.expected() for f in case.frames]
            (folder / f"{case.name}.bin").write_bytes(data)
            (folder / f"{case.name}.expected.json").write_text(
                json.dumps(sidecar, indent=2) + "\n", encoding="utf-8"
            )


def _snapshot(fixtures_root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for kind in ("valid", "invalid"):
        folder = fixtures_root / kind / REL_DIR
        if folder.is_dir():
            for path in sorted(folder.iterdir()):
                files[f"{kind}/{path.name}"] = path.read_bytes()
    return files


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    fixtures_root = Path(__file__).resolve().parents[1] / "schemas" / "fixtures"
    if args == ["--check"]:
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp))
            if _snapshot(Path(tmp)) != _snapshot(fixtures_root):
                print(
                    "Probe frame fixtures are stale. Run python3 tools/gen_probe_fixtures.py.",
                    file=sys.stderr,
                )
                return 1
        print("Probe frame fixtures are up to date.")
        return 0
    if args:
        print("usage: python3 tools/gen_probe_fixtures.py [--check]", file=sys.stderr)
        return 2
    write(fixtures_root)
    print(f"Wrote {fixtures_root / 'valid' / REL_DIR} and {fixtures_root / 'invalid' / REL_DIR}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
