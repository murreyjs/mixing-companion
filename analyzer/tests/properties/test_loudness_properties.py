"""Invariants of loudness (F4 plan Phase 3, goals.md Testing Requirements).

Gain is checked only where every block stays above the absolute gate before and after the gain,
since a block crossing the gate legitimately changes the integrated value.
"""

from __future__ import annotations

import numpy as np
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from mixcompanion.audio import Audio
from mixcompanion.measures.loudness import LOUDNESS, LoudnessResult
from tests.properties.strategies import (
    SAMPLE_RATE,
    apply_gain,
    assert_db_shift,
    gains_db,
    stereo_signals,
)

GATE_MARGIN_LUFS = -69.0


def _above_gate(result: LoudnessResult) -> bool:
    values = [*result.momentary_lufs, *result.short_term_lufs]
    return all(v is not None and v > GATE_MARGIN_LUFS for v in values)


def _assert_series_shift(
    before: tuple[float | None, ...], after: tuple[float | None, ...], gain_db: float
) -> None:
    assert len(before) == len(after)
    for b, a in zip(before, after, strict=True):
        assert_db_shift(b, a, gain_db)


@settings(max_examples=40, deadline=None)
@given(audio=stereo_signals(), gain_db=gains_db())
def test_gain_shifts_integrated_and_momentary(audio: Audio, gain_db: float) -> None:
    before = LOUDNESS.measure(audio)
    after = LOUDNESS.measure(apply_gain(audio, gain_db))
    assume(_above_gate(before) and _above_gate(after))
    assert_db_shift(before.integrated_lufs, after.integrated_lufs, gain_db)
    _assert_series_shift(before.momentary_lufs, after.momentary_lufs, gain_db)


@settings(max_examples=15, deadline=None)
@given(audio=stereo_signals(min_seconds=3.0, max_seconds=3.5), gain_db=gains_db())
def test_gain_shifts_short_term(audio: Audio, gain_db: float) -> None:
    before = LOUDNESS.measure(audio)
    after = LOUDNESS.measure(apply_gain(audio, gain_db))
    assume(_above_gate(before) and _above_gate(after))
    assert before.short_term_lufs
    _assert_series_shift(before.short_term_lufs, after.short_term_lufs, gain_db)
    assert_db_shift(before.short_term_lufs_max, after.short_term_lufs_max, gain_db)


@settings(max_examples=40, deadline=None)
@given(audio=stereo_signals())
def test_channel_swap_changes_nothing(audio: Audio) -> None:
    swapped = Audio(samples=audio.samples[:, ::-1].copy(), sample_rate=audio.sample_rate)
    before = LOUDNESS.measure(audio)
    after = LOUDNESS.measure(swapped)
    assert_db_shift(before.integrated_lufs, after.integrated_lufs, 0.0, tolerance=1e-9)
    assert_db_shift(before.short_term_lufs_max, after.short_term_lufs_max, 0.0, tolerance=1e-9)
    for b, a in zip(before.momentary_lufs, after.momentary_lufs, strict=True):
        assert_db_shift(b, a, 0.0, tolerance=1e-9)


@settings(max_examples=30, deadline=None)
@given(
    frames=st.integers(min_value=0, max_value=4 * SAMPLE_RATE),
    channels=st.integers(min_value=1, max_value=2),
)
def test_digital_silence_of_any_length_gives_none(frames: int, channels: int) -> None:
    result = LOUDNESS.measure(Audio(samples=np.zeros((frames, channels)), sample_rate=SAMPLE_RATE))
    assert result.integrated_lufs is None
    assert result.short_term_lufs_max is None
    assert all(v is None for v in (*result.momentary_lufs, *result.short_term_lufs))


@settings(max_examples=30, deadline=None)
@given(audio=stereo_signals(min_seconds=0.01, max_seconds=0.399))
def test_shorter_than_one_block_gives_none(audio: Audio) -> None:
    result = LOUDNESS.measure(audio)
    assert result.integrated_lufs is None
    assert result.momentary_lufs == ()
    assert result.short_term_lufs_max is None
    assert result.short_term_lufs == ()


@settings(max_examples=20, deadline=None)
@given(audio=stereo_signals(min_seconds=0.4, max_seconds=2.99))
def test_shorter_than_three_seconds_has_no_short_term(audio: Audio) -> None:
    result = LOUDNESS.measure(audio)
    assert result.momentary_lufs
    assert result.short_term_lufs == ()
    assert result.short_term_lufs_max is None
