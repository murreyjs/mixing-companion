"""The shared property-test helpers behave as the measurement properties assume (F4 Phase 1)."""

import numpy as np
import pytest
from hypothesis import given, settings

from mixcompanion.audio import Audio
from tests.properties.strategies import (
    MAX_SECONDS,
    MIN_SECONDS,
    SAMPLE_RATE,
    apply_gain,
    assert_db_shift,
    gains_db,
    stereo_signals,
)


@settings(max_examples=25, deadline=None)
@given(audio=stereo_signals())
def test_stereo_signals_are_bounded_stereo_audio(audio: Audio) -> None:
    assert audio.channels == 2
    assert audio.sample_rate == SAMPLE_RATE
    assert MIN_SECONDS <= audio.duration_seconds <= MAX_SECONDS
    assert np.all(np.isfinite(audio.samples))
    peak = float(np.max(np.abs(audio.samples)))
    assert 0.0 < peak <= 0.5


@settings(max_examples=25, deadline=None)
@given(audio=stereo_signals(), gain=gains_db())
def test_gain_stays_in_range_and_scales(audio: Audio, gain: float) -> None:
    louder = apply_gain(audio, gain)
    assert louder.sample_rate == audio.sample_rate
    assert np.max(np.abs(louder.samples)) <= 1.0
    np.testing.assert_allclose(louder.samples, audio.samples * 10 ** (gain / 20))


def test_assert_db_shift_accepts_an_exact_shift() -> None:
    assert_db_shift(-20.0, -14.0, 6.0)
    assert_db_shift(-20.0, -14.005, 6.0)


def test_assert_db_shift_rejects_a_wrong_shift() -> None:
    with pytest.raises(AssertionError):
        assert_db_shift(-20.0, -13.0, 6.0)


def test_assert_db_shift_handles_none() -> None:
    assert_db_shift(None, None, 6.0)
    with pytest.raises(AssertionError):
        assert_db_shift(None, -14.0, 6.0)
    with pytest.raises(AssertionError):
        assert_db_shift(-20.0, None, 6.0)
