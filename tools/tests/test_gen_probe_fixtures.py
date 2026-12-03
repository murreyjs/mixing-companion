"""Tests for tools/gen_probe_fixtures.py: the committed frame fixtures are what it generates."""

import json
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import gen_probe_fixtures  # noqa: E402


def test_committed_fixtures_are_up_to_date() -> None:
    assert gen_probe_fixtures.main(["--check"]) == 0


def test_generation_is_deterministic(tmp_path: Path) -> None:
    gen_probe_fixtures.write(tmp_path / "a")
    gen_probe_fixtures.write(tmp_path / "b")
    first = gen_probe_fixtures._snapshot(tmp_path / "a")
    assert first
    assert first == gen_probe_fixtures._snapshot(tmp_path / "b")


def test_audio_length_prefix_follows_the_spec(tmp_path: Path) -> None:
    gen_probe_fixtures.write(tmp_path)
    folder = tmp_path / "valid" / gen_probe_fixtures.REL_DIR
    data = (folder / "stereo-playing.bin").read_bytes()
    sidecar = json.loads((folder / "stereo-playing.expected.json").read_text())
    (frame,) = sidecar["frames"]
    (length,) = struct.unpack_from("<I", data)
    assert length == 48 + 4 * frame["frame_count"] * frame["channel_count"]
    assert len(data) == 4 + length
    assert data[4:8] == b"MCPF"


def test_rejects_unknown_arguments() -> None:
    assert gen_probe_fixtures.main(["--bogus"]) == 2
