"""Invariants of band energies (F4 plan Phase 4, goals.md Testing Requirements).

Gain is checked only on bands that hold real signal: within 100 dB of the strongest band and
above the silence floor before and after the gain. Far from a pure sine, a 6th-order filter's
output is float rounding noise, which doesn't scale exactly with the input.

Leading silence lowers every band by exactly the length ratio, since the energy is the mean over
the whole file (the same consequence as RMS in goals.md Decision 4), and the filters start from
zero state, so zeros in front only delay the output.
"""

from __future__ import annotations

import math

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.typing import NDArray

from mixcompanion.audio import Audio
from mixcompanion.measures.bands import BAND_ENERGIES, SILENCE_MEAN_SQUARE, band_blocks
from mixcompanion.measures.regions import region_energies_db
from tests.properties.strategies import (
    SAMPLE_RATE,
    apply_gain,
    assert_db_shift,
    gains_db,
    stereo_signals,
)

SIGNAL_RANGE_DB = 100.0
FLOOR_MARGIN_DB = 30.0
FLOOR_DB = 10 * math.log10(SILENCE_MEAN_SQUARE) + FLOOR_MARGIN_DB


def _energies(audio: Audio) -> list[float | None]:
    return [e.energy_db for e in BAND_ENERGIES.measure(audio).energies]


def _short(max_seconds: float = 0.5) -> st.SearchStrategy[Audio]:
    return stereo_signals(min_seconds=0.05, max_seconds=max_seconds)


@settings(max_examples=25, deadline=None)
@given(audio=_short(), gain_db=gains_db())
def test_gain_shifts_every_band_by_the_gain(audio: Audio, gain_db: float) -> None:
    before = _energies(audio)
    after = _energies(apply_gain(audio, gain_db))
    strongest = max(v for v in before if v is not None)
    for b, a in zip(before, after, strict=True):
        if b is None or a is None or b < strongest - SIGNAL_RANGE_DB:
            continue
        if min(b, a) < FLOOR_DB:
            continue
        assert_db_shift(b, a, gain_db)


@settings(max_examples=25, deadline=None)
@given(audio=_short())
def test_channel_swap_changes_nothing(audio: Audio) -> None:
    swapped = Audio(samples=audio.samples[:, ::-1].copy(), sample_rate=audio.sample_rate)
    for b, a in zip(_energies(audio), _energies(swapped), strict=True):
        assert_db_shift(b, a, 0.0, tolerance=1e-9)


@settings(max_examples=25, deadline=None)
@given(audio=_short(0.3), lead_seconds=st.floats(min_value=0.0, max_value=0.3))
def test_leading_silence_lowers_every_band_by_the_length_ratio(
    audio: Audio, lead_seconds: float
) -> None:
    lead = np.zeros((int(lead_seconds * SAMPLE_RATE), audio.channels))
    shifted = Audio(samples=np.concatenate([lead, audio.samples]), sample_rate=audio.sample_rate)
    drop = -10 * math.log10(shifted.frames / audio.frames)
    before = _energies(audio)
    after = _energies(shifted)
    for b, a in zip(before, after, strict=True):
        if b is None or a is None or min(b, a) < FLOOR_DB:
            continue
        assert_db_shift(b, a, drop, tolerance=1e-6)


@settings(max_examples=10, deadline=None)
@given(audio=_short(0.3))
def test_every_band_has_a_value_at_44k1(audio: Audio) -> None:
    noise = np.random.Generator(np.random.PCG64(0)).standard_normal(audio.samples.shape)
    at_44k1 = Audio(samples=audio.samples + 0.01 * noise, sample_rate=44_100)
    assert all(e is not None for e in _energies(at_44k1))


@settings(max_examples=10, deadline=None)
@given(audio=_short(0.3))
def test_bands_above_nyquist_are_none_at_32k(audio: Audio) -> None:
    noise = np.random.Generator(np.random.PCG64(0)).standard_normal(audio.samples.shape)
    result = BAND_ENERGIES.measure(Audio(samples=audio.samples + 0.01 * noise, sample_rate=32_000))
    for entry in result.energies:
        above = entry.band.low_hz >= 16_000
        assert (entry.energy_db is None) == above, entry.band.label


@settings(max_examples=25, deadline=None)
@given(
    frames=st.integers(min_value=0, max_value=4_800),
    channels=st.integers(min_value=1, max_value=2),
    rate=st.sampled_from([22_050, 32_000, 44_100, 48_000, 96_000]),
    seed=st.integers(min_value=0, max_value=2**32 - 1),
    silent=st.booleans(),
)
def test_always_31_bands_and_never_nan(
    frames: int, channels: int, rate: int, seed: int, silent: bool
) -> None:
    rng = np.random.Generator(np.random.PCG64(seed))
    samples = (
        np.zeros((frames, channels)) if silent else 0.5 * rng.standard_normal((frames, channels))
    )
    result = BAND_ENERGIES.measure(Audio(samples=samples, sample_rate=rate))
    assert len(result.energies) == 31
    for entry in result.energies:
        assert entry.energy_db is None or math.isfinite(entry.energy_db)
        if silent:
            assert entry.energy_db is None


def _block_and_region_db(audio: Audio) -> NDArray[np.float64]:
    """Every block energy and every whole-file and per-block region energy, in dB (NaN for none)."""
    blocks = band_blocks(audio)
    with np.errstate(divide="ignore"):
        block_db = 10 * np.log10(blocks.mean_squares)
    return np.concatenate(
        [
            block_db.ravel(),
            region_energies_db(blocks.whole_file),
            region_energies_db(blocks.mean_squares).ravel(),
        ]
    )


@settings(max_examples=25, deadline=None)
@given(audio=_short(), gain_db=gains_db())
def test_gain_shifts_every_block_and_region_energy_by_the_gain(
    audio: Audio, gain_db: float
) -> None:
    before = _block_and_region_db(audio)
    after = _block_and_region_db(apply_gain(audio, gain_db))
    strongest = float(np.nanmax(before))
    for b, a in zip(before.tolist(), after.tolist(), strict=True):
        if math.isnan(b) or math.isnan(a) or b < strongest - SIGNAL_RANGE_DB:
            continue
        if min(b, a) < FLOOR_DB:
            continue
        assert_db_shift(b, a, gain_db)
