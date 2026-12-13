"""Audio input: read_audio and read_set (F4 plan Phase 1, goals.md Decision 13)."""

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf  # pyright: ignore[reportMissingTypeStubs]

from mixcompanion.audio import Audio, AudioError, read_audio, read_set

RATE = 48_000


def _write(path: Path, samples: np.ndarray, rate: int = RATE) -> Path:
    sf.write(path, samples, rate, subtype="FLOAT")
    return path


def _ramp(frames: int, channels: int) -> np.ndarray:
    data = np.linspace(-0.5, 0.5, frames * channels, dtype=np.float64)
    return data.reshape(frames, channels)


def test_mono_file_reads_as_one_column(tmp_path: Path) -> None:
    samples = np.linspace(-0.5, 0.5, 480)
    path = _write(tmp_path / "mono.wav", samples)
    audio = read_audio(path)
    assert audio.samples.shape == (480, 1)
    assert audio.samples.dtype == np.float64
    assert audio.sample_rate == RATE
    assert audio.path == path
    assert audio.channels == 1
    assert audio.frames == 480
    assert audio.duration_seconds == pytest.approx(0.01)
    # float32 on disk, so the values come back to float32 precision.
    np.testing.assert_allclose(audio.samples[:, 0], samples, atol=1e-7)


def test_stereo_file_keeps_channel_order(tmp_path: Path) -> None:
    samples = _ramp(100, 2)
    audio = read_audio(_write(tmp_path / "stereo.wav", samples))
    assert audio.samples.shape == (100, 2)
    assert audio.channels == 2
    np.testing.assert_allclose(audio.samples, samples, atol=1e-7)


def test_more_than_two_channels_is_refused(tmp_path: Path) -> None:
    path = _write(tmp_path / "three.wav", _ramp(100, 3))
    with pytest.raises(AudioError, match="3 channels"):
        read_audio(path)


def test_empty_file_is_refused(tmp_path: Path) -> None:
    path = _write(tmp_path / "empty.wav", np.zeros((0, 2)))
    with pytest.raises(AudioError, match="no audio"):
        read_audio(path)


def test_unreadable_file_is_an_audio_error(tmp_path: Path) -> None:
    path = tmp_path / "not-audio.wav"
    path.write_text("hello")
    with pytest.raises(AudioError, match=r"not-audio\.wav"):
        read_audio(path)


def test_missing_file_is_an_audio_error(tmp_path: Path) -> None:
    with pytest.raises(AudioError, match=r"missing\.wav"):
        read_audio(tmp_path / "missing.wav")


def test_audio_is_frozen(tmp_path: Path) -> None:
    audio = read_audio(_write(tmp_path / "a.wav", _ramp(10, 1)))
    with pytest.raises(AttributeError):
        audio.sample_rate = 44_100  # type: ignore[misc]


def test_read_set_keeps_argument_order(tmp_path: Path) -> None:
    a = _write(tmp_path / "a.wav", _ramp(100, 1))
    b = _write(tmp_path / "b.wav", _ramp(100, 2))
    audio_set = read_set([b, a])
    assert [x.path for x in audio_set.audios] == [b, a]
    assert audio_set.sample_rate == RATE
    assert audio_set.frames == 100
    assert audio_set.trimmed_frames == (0, 0)


def test_read_set_cuts_to_the_shortest_file(tmp_path: Path) -> None:
    long = _write(tmp_path / "long.wav", _ramp(150, 2))
    short = _write(tmp_path / "short.wav", _ramp(100, 1))
    audio_set = read_set([long, short])
    assert audio_set.frames == 100
    assert [x.frames for x in audio_set.audios] == [100, 100]
    assert audio_set.trimmed_frames == (50, 0)
    # The start is kept: cutting removes the tail.
    np.testing.assert_allclose(audio_set.audios[0].samples, _ramp(150, 2)[:100], atol=1e-7)


def test_read_set_refuses_different_sample_rates(tmp_path: Path) -> None:
    a = _write(tmp_path / "a.wav", _ramp(100, 1), rate=48_000)
    b = _write(tmp_path / "b.wav", _ramp(100, 1), rate=44_100)
    with pytest.raises(AudioError, match="sample rate"):
        read_set([a, b])


def test_read_set_refuses_no_files() -> None:
    with pytest.raises(AudioError, match="no files"):
        read_set([])


def test_audio_can_be_built_in_memory() -> None:
    audio = Audio(samples=np.zeros((48, 2)), sample_rate=RATE)
    assert audio.path is None
    assert audio.duration_seconds == pytest.approx(0.001)
