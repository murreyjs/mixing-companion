"""Invariants of crest factor and level (F4 plan Phase 2, goals.md Testing Requirements)."""

import math

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from mixcompanion.audio import Audio
from mixcompanion.measures.crest import CREST
from tests.properties.strategies import (
    SAMPLE_RATE,
    apply_gain,
    assert_db_shift,
    gains_db,
    stereo_signals,
)


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals(), gain_db=gains_db())
def test_gain_shifts_peak_and_rms_and_leaves_crest_unchanged(audio: Audio, gain_db: float) -> None:
    before = CREST.measure(audio)
    after = CREST.measure(apply_gain(audio, gain_db))
    assert_db_shift(before.peak_dbfs, after.peak_dbfs, gain_db)
    assert_db_shift(before.rms_dbfs, after.rms_dbfs, gain_db)
    assert_db_shift(before.crest_db, after.crest_db, 0.0)


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals())
def test_channel_swap_changes_nothing(audio: Audio) -> None:
    swapped = Audio(samples=audio.samples[:, ::-1].copy(), sample_rate=audio.sample_rate)
    before = CREST.measure(audio)
    after = CREST.measure(swapped)
    assert after.peak_dbfs == before.peak_dbfs
    assert_db_shift(before.rms_dbfs, after.rms_dbfs, 0.0, tolerance=1e-9)
    assert_db_shift(before.crest_db, after.crest_db, 0.0, tolerance=1e-9)


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals(), lead_seconds=st.floats(min_value=0.0, max_value=1.0))
def test_leading_silence_leaves_the_peak_unchanged(audio: Audio, lead_seconds: float) -> None:
    lead = np.zeros((int(lead_seconds * SAMPLE_RATE), audio.channels))
    shifted = Audio(samples=np.concatenate([lead, audio.samples]), sample_rate=audio.sample_rate)
    assert CREST.measure(shifted).peak_dbfs == CREST.measure(audio).peak_dbfs


@settings(max_examples=50, deadline=None)
@given(
    frames=st.integers(min_value=0, max_value=64),
    channels=st.integers(min_value=1, max_value=2),
)
def test_digital_silence_of_any_length_gives_none(frames: int, channels: int) -> None:
    result = CREST.measure(Audio(samples=np.zeros((frames, channels)), sample_rate=SAMPLE_RATE))
    assert (result.peak_dbfs, result.rms_dbfs, result.crest_db) == (None, None, None)


@settings(max_examples=50, deadline=None)
@given(
    samples=st.lists(
        # 32-bit floats, as in any real file: float64 values below about 1e-154 square to 0 and
        # count as silence (see the crest module docstring).
        st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, width=32),
        min_size=1,
        max_size=8,
    ).filter(lambda xs: any(x != 0.0 for x in xs))
)
def test_very_short_signals_give_finite_values(samples: list[float]) -> None:
    result = CREST.measure(
        Audio(samples=np.array(samples, dtype=np.float64)[:, np.newaxis], sample_rate=SAMPLE_RATE)
    )
    for value in (result.peak_dbfs, result.rms_dbfs, result.crest_db):
        assert value is not None and math.isfinite(value)
    assert result.crest_db is not None and result.crest_db >= 0.0
