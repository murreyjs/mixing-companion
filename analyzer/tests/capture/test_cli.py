"""The capture command end to end against fake probes (F3 Phase 3, capture/cli.py; REQ-10)."""

from __future__ import annotations

import asyncio
import json
import tomllib
from collections.abc import Awaitable, Callable
from pathlib import Path

import numpy as np
import pytest
from fake_probe import FakeProbe, Segment, song_signal
from numpy.typing import NDArray

from mixcompanion.capture.cli import capture, main, parse_args
from mixcompanion.capture.server import DEFAULT_PORT, CaptureServer
from mixcompanion.capture.wav import read_float32
from mixcompanion.capture.writer import SIDECAR_NAME

RATE = 8000.0
LOOP = 12000
PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def _run(
    probes: list[FakeProbe],
    scripts: list[tuple[list[Segment], list[Segment] | None]],
    record: Callable[[CaptureServer], Awaitable[Path]],
) -> Path:
    """Connects the probes, plays their scripts and returns what ``record`` returns."""

    async def main() -> Path:
        async with CaptureServer(port=0) as server:
            for probe in probes:
                probe.port = server.port
                await probe.connect()
            players = [
                asyncio.create_task(probe.run_script(intro, loop))
                for probe, (intro, loop) in zip(probes, scripts, strict=True)
            ]
            sidecar = await asyncio.wait_for(record(server), 30.0)
            await asyncio.wait_for(asyncio.gather(*players), 10.0)
            for probe in probes:
                await probe.close()
            return sidecar

    return asyncio.run(main())


def _read(path: Path) -> NDArray[np.float32]:
    data, rate = read_float32(path)
    assert rate == int(RATE)
    return data


def test_loop_capture_writes_one_full_pass_bit_exact(tmp_path: Path) -> None:
    a = FakeProbe(0, sample_rate=RATE, channel_count=2, probe_tag=1)
    b = FakeProbe(0, sample_rate=RATE, channel_count=1, probe_tag=2)
    stopped = Segment(0, 0, is_playing=False)
    scripts: list[tuple[list[Segment], list[Segment] | None]] = [
        ([stopped, Segment(5000, LOOP)], [Segment(0, LOOP, sizes=(128, 512, 64))]),
        ([stopped, Segment(7000, LOOP, sizes=(256,))], [Segment(0, LOOP, sizes=(37, 400))]),
    ]

    sidecar_path = _run(
        [a, b], scripts, lambda server: capture(server, tmp_path, probes=2, timeout=20.0)
    )

    assert sidecar_path == tmp_path / SIDECAR_NAME
    sidecar = json.loads(sidecar_path.read_text())
    assert (sidecar["mode"], sidecar["start_sample"], sidecar["length"]) == ("loop", 0, LOOP)
    probes = {p["probe_instance_id"]: p for p in sidecar["probes"]}
    assert set(probes) == {a.probe_id, b.probe_id}
    assert probes[a.probe_id]["probe_tag"] == 1
    for probe in (a, b):
        entry = probes[probe.probe_id]
        assert entry["gaps"] == []
        assert entry["sequence_gaps"] == []
        assert entry["dropped_frames"] == 0
        audio = _read(tmp_path / entry["file"])
        assert audio.tobytes() == song_signal(0, LOOP, probe.channel_count).tobytes()


def test_seconds_capture_with_a_latency_offset(tmp_path: Path) -> None:
    a = FakeProbe(0, sample_rate=RATE, channel_count=2)
    late = FakeProbe(0, sample_rate=RATE, channel_count=2, delay=64)
    scripts: list[tuple[list[Segment], list[Segment] | None]] = [
        ([Segment(2000, 10**7)], None),
        ([Segment(2500, 10**7, sizes=(100,))], None),
    ]

    sidecar_path = _run(
        [a, late],
        scripts,
        lambda server: capture(
            server, tmp_path, probes=2, seconds=1.0, offsets={late.probe_id: 64}, timeout=20.0
        ),
    )

    sidecar = json.loads(sidecar_path.read_text())
    assert sidecar["mode"] == "span"
    # The late probe starts at host time 2500, which is song position 2500 - 64.
    assert (sidecar["start_sample"], sidecar["length"]) == (2436, int(RATE))
    entries = {p["probe_instance_id"]: p for p in sidecar["probes"]}
    assert entries[late.probe_id]["latency_offset"] == 64
    expected = song_signal(2436, int(RATE), 2).tobytes()
    assert _read(tmp_path / entries[a.probe_id]["file"]).tobytes() == expected
    assert _read(tmp_path / entries[late.probe_id]["file"]).tobytes() == expected


def test_without_a_probe_count_it_waits_for_probes_to_settle(tmp_path: Path) -> None:
    probe = FakeProbe(0, sample_rate=RATE, channel_count=1)
    sidecar_path = _run(
        [probe],
        [([Segment(0, 10**7)], None)],
        lambda server: capture(server, tmp_path, settle=0.2, seconds=1.0, timeout=20.0),
    )
    sidecar = json.loads(sidecar_path.read_text())
    assert [p["probe_instance_id"] for p in sidecar["probes"]] == [probe.probe_id]


def test_capture_times_out_without_probes(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with CaptureServer(port=0) as server:
            await capture(server, tmp_path, timeout=0.2)

    with pytest.raises(TimeoutError):
        asyncio.run(scenario())


def test_parse_args_defaults() -> None:
    args = parse_args(["--out", "captures"])
    assert args.out == Path("captures")
    assert args.port == DEFAULT_PORT
    assert args.probes is None
    assert args.seconds is None
    assert args.offsets == {}


def test_parse_args_offsets_and_options() -> None:
    args = parse_args(
        [
            "--out",
            "x",
            "--port",
            "0",
            "--probes",
            "3",
            "--seconds",
            "4.5",
            "--timeout",
            "9",
            "--offset",
            "a=64",
            "--offset",
            "b=-3",
        ]
    )
    assert (args.port, args.probes, args.seconds, args.timeout) == (0, 3, 4.5, 9.0)
    assert args.offsets == {"a": 64, "b": -3}


@pytest.mark.parametrize("bad", ["a", "a=", "a=1.5", "=4"])
def test_parse_args_rejects_bad_offsets(bad: str) -> None:
    with pytest.raises(SystemExit) as error:
        parse_args(["--out", "x", "--offset", bad])
    assert error.value.code == 2


def test_main_reports_a_timeout_and_returns_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--out", str(tmp_path), "--port", "0", "--timeout", "0.2"]) == 1
    assert "timed out" in capsys.readouterr().err


def test_console_script_is_declared() -> None:
    with PYPROJECT.open("rb") as f:
        scripts = tomllib.load(f)["project"]["scripts"]
    assert scripts["mixcompanion-capture"] == "mixcompanion.capture.cli:main"
