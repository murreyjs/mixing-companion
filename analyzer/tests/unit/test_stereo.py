"""The stereo measurement: identity, registration and edge cases (F4 plan Phase 6, Decision 6)."""

from __future__ import annotations

import numpy as np
import pytest

from mixcompanion.audio import Audio
from mixcompanion.measures import REGISTRY, measure_versions
from mixcompanion.measures.stereo import STEREO, StereoResult
from mixcompanion.measures.transients import TRANSIENTS

RATE = 48_000


def _stereo(left: np.ndarray, right: np.ndarray) -> Audio:
    return Audio(samples=np.stack([left, right], axis=1), sample_rate=RATE)


def _sine(phase: float, seconds: float = 1.0) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    return 0.5 * np.sin(2 * np.pi * 1000.0 * t + phase)


def test_stereo_is_named_versioned_and_registered_after_transients() -> None:
    assert STEREO.name == "stereo"
    assert STEREO.version == "0.1.0"
    assert REGISTRY.index(STEREO) == REGISTRY.index(TRANSIENTS) + 1
    assert "stereo" in measure_versions()


def test_quadrature_sines_are_uncorrelated_and_half_wide() -> None:
    # A whole number of 1 kHz periods, so sin·cos sums to 0 and both channels have equal energy.
    result = STEREO.measure(_stereo(_sine(0.0), _sine(np.pi / 2)))
    assert isinstance(result, StereoResult)
    assert result.correlation == pytest.approx(0.0, abs=1e-9)
    assert result.width == pytest.approx(0.5, abs=1e-9)


def test_correlation_ignores_level_difference_but_width_does_not() -> None:
    # R = L/2: fully correlated, M = 3L/4, S = L/4, so width = 1/(9 + 1).
    left = _sine(0.0)
    result = STEREO.measure(_stereo(left, left / 2))
    assert result.correlation == pytest.approx(1.0, abs=1e-12)
    assert result.width == pytest.approx(0.1, abs=1e-12)


@pytest.mark.parametrize("silent", [0, 1])
def test_one_silent_channel_gives_no_correlation_and_half_width(silent: int) -> None:
    channels = [_sine(0.0), _sine(0.0)]
    channels[silent] = np.zeros_like(channels[silent])
    result = STEREO.measure(_stereo(channels[0], channels[1]))
    assert result.correlation is None
    assert result.width == pytest.approx(0.5, abs=1e-12)


def test_mono_gives_none() -> None:
    result = STEREO.measure(Audio(samples=_sine(0.0)[:, np.newaxis], sample_rate=RATE))
    assert (result.correlation, result.width) == (None, None)


@pytest.mark.parametrize("frames", [0, 1, 64])
def test_silence_and_empty_stereo_give_none(frames: int) -> None:
    result = STEREO.measure(Audio(samples=np.zeros((frames, 2)), sample_rate=RATE))
    assert (result.correlation, result.width) == (None, None)


def test_results_are_plain_floats_within_range() -> None:
    rng = np.random.Generator(np.random.PCG64(1))
    noise = 0.1 * rng.standard_normal(RATE)
    for right in (noise, -noise, 0.3 * noise + 0.05 * rng.standard_normal(RATE)):
        result = STEREO.measure(_stereo(noise, right))
        assert type(result.correlation) is float and type(result.width) is float
        assert -1.0 <= result.correlation <= 1.0
        assert 0.0 <= result.width <= 1.0
