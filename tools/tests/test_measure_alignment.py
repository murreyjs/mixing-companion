"""Tests for tools/measure_alignment.py: offsets between two captured clicks (F3 Phase 3).

The clicks are band-limited Gaussian pulses, delayed by a fractional amount in the frequency
domain, so the true offset is known exactly.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import measure_alignment  # noqa: E402

RATE = 48000
LENGTH = RATE  # 1 s
CLICK_EVERY = 12000


def clicks(delay: float = 0.0, channels: int = 1) -> np.ndarray:
    """A click every 0.25 s, delayed by ``delay`` samples (any real number)."""
    times = np.arange(LENGTH)
    signal = np.zeros(LENGTH)
    for centre in range(1000, LENGTH, CLICK_EVERY):
        signal += np.exp(-0.5 * ((times - centre) / 1.5) ** 2)
    spectrum = np.fft.rfft(signal)
    frequencies = np.fft.rfftfreq(LENGTH)
    delayed = np.fft.irfft(spectrum * np.exp(-2j * np.pi * frequencies * delay), LENGTH)
    return np.repeat(delayed[:, None], channels, axis=1).astype(np.float32) * 0.5


@pytest.mark.parametrize("delay", [0.0, 1.0, 3.0, -5.0, 0.25, 0.5, 2.5, -0.7, 0.9])
def test_finds_known_offsets_to_a_tenth_of_a_sample(delay: float) -> None:
    measured = measure_alignment.measure_offset(clicks(), clicks(delay))
    assert measured == pytest.approx(delay, abs=0.1)


def test_uses_every_channel() -> None:
    reference = clicks(channels=2)
    other = clicks(2.0, channels=2)
    other[:, 0] = 0.0  # left silent: the right channel still carries the click
    assert measure_alignment.measure_offset(reference, other) == pytest.approx(2.0, abs=0.1)


def test_silence_is_an_error() -> None:
    silent = np.zeros((LENGTH, 1), dtype=np.float32)
    with pytest.raises(ValueError, match="silent"):
        measure_alignment.measure_offset(clicks(), silent)


def _capture(tmp_path: Path, delays: dict[str, float]) -> Path:
    """Writes WAVs and a sidecar shaped like mixcompanion-capture's output."""
    probes = []
    for probe_id, delay in delays.items():
        sf.write(str(tmp_path / f"{probe_id}.wav"), clicks(delay), RATE, subtype="FLOAT")
        probes.append(
            {
                "probe_instance_id": probe_id,
                "probe_tag": None,
                "file": f"{probe_id}.wav",
                "channel_count": 1,
                "sample_rate": float(RATE),
                "start_sample": 0,
                "length": LENGTH,
                "latency_offset": 0,
                "gaps": [],
                "sequence_gaps": [],
                "dropped_frames": 0,
                "tempo": {"min": 120.0, "max": 120.0},
            }
        )
    sidecar = {
        "format": "mixcompanion-capture",
        "version": 1,
        "mode": "loop",
        "sample_rate": float(RATE),
        "start_sample": 0,
        "length": LENGTH,
        "probes": probes,
    }
    path = tmp_path / "capture.json"
    path.write_text(json.dumps(sidecar))
    return path


def test_main_passes_within_tolerance(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sidecar = _capture(tmp_path, {"a": 0.0, "b": 0.6})
    assert measure_alignment.main([str(sidecar)]) == 0
    out = capsys.readouterr().out
    assert "PASS" in out
    assert "+0.6" in out


def test_main_fails_past_one_sample(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sidecar = _capture(tmp_path, {"a": 0.0, "b": -1.5})
    assert measure_alignment.main([str(sidecar)]) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out
    assert "-1.5" in out


def test_main_picks_probes_and_tolerance(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sidecar = _capture(tmp_path, {"a": 0.0, "b": 9.0, "c": 3.0})
    assert measure_alignment.main([str(sidecar), "--a", "a", "--b", "c", "--tolerance", "4"]) == 0
    assert "+3.0" in capsys.readouterr().out


def test_main_needs_two_probes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sidecar = _capture(tmp_path, {"a": 0.0})
    assert measure_alignment.main([str(sidecar)]) == 2
    assert "two probes" in capsys.readouterr().err


def test_main_rejects_an_unknown_probe(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sidecar = _capture(tmp_path, {"a": 0.0, "b": 0.0})
    assert measure_alignment.main([str(sidecar), "--b", "nope"]) == 2
    assert "nope" in capsys.readouterr().err
