"""WAV and sidecar output (F3 Phase 3, capture/writer.py; goals REQ-7, Decision 8)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fake_probe import song_signal

from mixcompanion.capture.align import AlignedProbe, Alignment, Gap
from mixcompanion.capture.session import SequenceGap
from mixcompanion.capture.writer import SIDECAR_NAME, ProbeStats, write_capture

A = "6f9619ff-8b86-4011-b42d-00c04fc964ff"
B = "0b8f5e8c-2f4e-4c55-9a4f-3f0d0e6b9a11"


def _alignment() -> Alignment:
    audio_a = song_signal(1000, 9000, 2)
    audio_a[0, 0] = np.float32(np.nan)  # special values survive bit for bit
    audio_a[1, 1] = np.float32(-0.0)
    audio_a[2, 0] = np.float32(1e-42)  # denormal
    audio_a[3, 1] = np.float32(4.0)  # over full scale
    return Alignment(
        sample_rate=48000.0,
        start=1000,
        length=9000,
        probes={
            A: AlignedProbe(
                audio=audio_a,
                gaps=[Gap(start=2000, length=128)],
                latency_offset=0,
                tempo_min=120.0,
                tempo_max=124.5,
            ),
            B: AlignedProbe(
                audio=song_signal(1000, 9000, 1),
                gaps=[],
                latency_offset=64,
                tempo_min=120.0,
                tempo_max=120.0,
            ),
        },
    )


def _stats() -> dict[str, ProbeStats]:
    return {
        A: ProbeStats(probe_tag=0x4FF, dropped_frames=2, sequence_gaps=[SequenceGap(5, 7)]),
        B: ProbeStats(probe_tag=None, dropped_frames=0, sequence_gaps=[]),
    }


def test_writes_one_float32_wav_per_probe_bit_exact(tmp_path: Path) -> None:
    alignment = _alignment()
    write_capture(tmp_path / "out", alignment, mode="loop", stats=_stats())
    for probe_id, probe in alignment.probes.items():
        path = tmp_path / "out" / f"{probe_id}.wav"
        info = sf.info(str(path))
        assert info.subtype == "FLOAT"
        assert info.samplerate == 48000
        assert info.channels == probe.audio.shape[1]
        data, _ = sf.read(str(path), dtype="float32", always_2d=True)
        assert data.tobytes() == probe.audio.tobytes()


def test_writes_the_sidecar(tmp_path: Path) -> None:
    path = write_capture(tmp_path, _alignment(), mode="span", stats=_stats())
    assert path == tmp_path / SIDECAR_NAME
    sidecar = json.loads(path.read_text())
    assert sidecar["format"] == "mixcompanion-capture"
    assert sidecar["version"] == 1
    assert sidecar["mode"] == "span"
    assert sidecar["sample_rate"] == 48000.0
    assert sidecar["start_sample"] == 1000
    assert sidecar["length"] == 9000
    probes = {p["probe_instance_id"]: p for p in sidecar["probes"]}
    assert probes[A] == {
        "probe_instance_id": A,
        "probe_tag": 0x4FF,
        "file": f"{A}.wav",
        "channel_count": 2,
        "sample_rate": 48000.0,
        "start_sample": 1000,
        "length": 9000,
        "latency_offset": 0,
        "gaps": [{"start": 2000, "length": 128}],
        "sequence_gaps": [{"expected": 5, "received": 7}],
        "dropped_frames": 2,
        "tempo": {"min": 120.0, "max": 124.5},
    }
    assert probes[B]["probe_tag"] is None
    assert probes[B]["latency_offset"] == 64
    assert probes[B]["channel_count"] == 1


def test_fractional_sample_rates_are_refused(tmp_path: Path) -> None:
    alignment = _alignment()
    odd = Alignment(sample_rate=44100.5, start=0, length=alignment.length, probes=alignment.probes)
    with pytest.raises(ValueError, match="sample rate"):
        write_capture(tmp_path, odd, mode="span", stats=_stats())
