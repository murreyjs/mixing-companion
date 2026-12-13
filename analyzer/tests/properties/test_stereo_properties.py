"""Invariants of stereo correlation and width (F4 plan Phase 6, goals.md Testing Requirements)."""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mixcompanion.audio import Audio
from mixcompanion.measures.stereo import STEREO, StereoResult
from tests.properties.strategies import SAMPLE_RATE, apply_gain, gains_db, stereo_signals

TOLERANCE = 1e-9


def _with(audio: Audio, samples: np.ndarray) -> Audio:
    return Audio(samples=samples, sample_rate=audio.sample_rate)


def _assert_same(before: StereoResult, after: StereoResult) -> None:
    for field in ("correlation", "width"):
        a, b = getattr(before, field), getattr(after, field)
        if a is None or b is None:
            assert a is None and b is None, f"{field}: {a} -> {b}"
        else:
            assert b == pytest.approx(a, abs=TOLERANCE), field


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals())
def test_values_stay_in_range(audio: Audio) -> None:
    result = STEREO.measure(audio)
    assert result.correlation is not None and -1.0 <= result.correlation <= 1.0
    assert result.width is not None and 0.0 <= result.width <= 1.0


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals(), channel=st.integers(min_value=0, max_value=1))
def test_flipping_one_channels_polarity_flips_correlation_and_mirrors_width(
    audio: Audio, channel: int
) -> None:
    flipped = audio.samples.copy()
    flipped[:, channel] *= -1
    before = STEREO.measure(audio)
    after = STEREO.measure(_with(audio, flipped))
    assert before.correlation is not None and after.correlation is not None
    assert before.width is not None and after.width is not None
    assert after.correlation == pytest.approx(-before.correlation, abs=TOLERANCE)
    assert after.width == pytest.approx(1.0 - before.width, abs=TOLERANCE)


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals())
def test_channel_swap_changes_nothing(audio: Audio) -> None:
    swapped = _with(audio, audio.samples[:, ::-1].copy())
    _assert_same(STEREO.measure(audio), STEREO.measure(swapped))


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals(), gain_db=gains_db())
def test_gain_on_both_channels_changes_nothing(audio: Audio, gain_db: float) -> None:
    _assert_same(STEREO.measure(audio), STEREO.measure(apply_gain(audio, gain_db)))


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals(), lead_seconds=st.floats(min_value=0.0, max_value=1.0))
def test_leading_silence_changes_nothing(audio: Audio, lead_seconds: float) -> None:
    lead = np.zeros((int(lead_seconds * SAMPLE_RATE), 2))
    shifted = _with(audio, np.concatenate([lead, audio.samples]))
    _assert_same(STEREO.measure(audio), STEREO.measure(shifted))
