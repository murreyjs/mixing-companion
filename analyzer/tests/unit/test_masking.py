"""The masking relation: band-energy overlap per pair of tracks and per octave region (F5 plan
Phase 5, REQ-4, goals.md Decisions 6 to 8)."""

from __future__ import annotations

import time

import numpy as np
import pytest
from numpy.typing import NDArray

from mixcompanion.audio import Audio
from mixcompanion.measures.bands import band_blocks
from mixcompanion.measures.regions import REGIONS
from mixcompanion.relations.masking import (
    FLOOR_DB,
    MASKING_VERSION,
    PROMINENCE_DB,
    WINDOW_DB,
    RegionLevels,
    overlap_ratios,
)

RATE = 48_000
R63 = [r.label for r in REGIONS].index("63")
R4000 = [r.label for r in REGIONS].index("4000")


def band_noise(
    low_hz: float = 50.0,
    high_hz: float = 80.0,
    seconds: float = 2.0,
    rms: float = 0.1,
    seed: int = 0,
) -> Audio:
    """Mono noise with no content outside `low_hz`-`high_hz` (an FFT brick wall)."""
    frames = round(seconds * RATE)
    spectrum = np.fft.rfft(np.random.default_rng(seed).standard_normal(frames))
    freqs = np.fft.rfftfreq(frames, 1 / RATE)
    spectrum[(freqs < low_hz) | (freqs > high_hz)] = 0
    mono = np.fft.irfft(spectrum, n=frames)
    mono *= rms / np.sqrt(np.mean(mono**2))
    return Audio(samples=mono[:, None], sample_rate=RATE)


def scaled(audio: Audio, gain_db: float) -> Audio:
    return Audio(samples=audio.samples * 10 ** (gain_db / 20), sample_rate=audio.sample_rate)


def levels(audio: Audio) -> RegionLevels:
    return RegionLevels.from_blocks(band_blocks(audio))


def pair(
    a: RegionLevels, b: RegionLevels, gains: tuple[float, float] = (0.0, 0.0)
) -> NDArray[np.float64]:
    """The ratio per region for the pair (a, b)."""
    return overlap_ratios([a, b], gains_db=list(gains))[0, 1]


def flat(blocks_db: list[float], whole_db: float | None = None) -> RegionLevels:
    """Levels with `blocks_db` in every region; the whole file at `whole_db` (default the
    loudest block) in every region, so every region is prominent."""
    blocks = np.tile(np.array(blocks_db, dtype=np.float64), (len(REGIONS), 1))
    whole = np.nanmax(blocks_db) if whole_db is None else whole_db
    return RegionLevels(blocks_db=blocks, whole_file_db=np.full(len(REGIONS), whole))


def test_constants_follow_decision_6() -> None:
    assert (FLOOR_DB, WINDOW_DB, PROMINENCE_DB) == (-60.0, 6.0, 12.0)
    assert MASKING_VERSION == "0.1.0"


def test_levels_come_from_the_band_blocks() -> None:
    audio = band_noise()
    result = levels(audio)
    blocks = band_blocks(audio)
    assert result.blocks_db.shape == (len(REGIONS), blocks.mean_squares.shape[1])
    assert result.whole_file_db.shape == (len(REGIONS),)
    assert result.whole_file_db[R63] == pytest.approx(-20.0, abs=1.0)


# --- analytic --------------------------------------------------------------------------------


def test_the_same_band_noise_overlaps_fully_in_its_region_and_is_none_elsewhere() -> None:
    noise = levels(band_noise())
    ratios = pair(noise, noise)
    assert ratios.shape == (len(REGIONS),)
    assert ratios[R63] == 1.0
    assert np.isnan(ratios[R4000])


def test_a_track_against_silence_is_none_everywhere() -> None:
    noise = band_noise()
    silence = Audio(samples=np.zeros_like(noise.samples), sample_rate=RATE)
    assert np.isnan(pair(levels(noise), levels(silence))).all()


def test_two_tracks_12_db_apart_do_not_overlap() -> None:
    noise = band_noise()
    ratios = pair(levels(noise), levels(scaled(noise, -12.0)))
    assert ratios[R63] == 0.0


def test_different_noise_in_the_same_region_overlaps_mostly() -> None:
    ratios = pair(levels(band_noise(seed=1)), levels(band_noise(seed=2)))
    assert ratios[R63] > 0.9


def test_the_ratio_is_overlapping_blocks_over_blocks_where_either_is_active() -> None:
    # Blocks: both active and close, both active and far apart, only a, neither.
    a = flat([-20.0, -20.0, -20.0, -80.0])
    b = flat([-22.0, -40.0, -80.0, -80.0])
    assert pair(a, b) == pytest.approx(np.full(len(REGIONS), 1 / 3))


def test_the_window_is_plus_or_minus_6_db() -> None:
    a = flat([-20.0, -20.0])
    assert (pair(a, flat([-25.9, -14.1])) == 1.0).all()
    assert (pair(a, flat([-26.1, -13.9])) == 0.0).all()


def test_blocks_below_the_floor_are_not_active() -> None:
    a = flat([-59.0, -61.0], whole_db=-50.0)
    b = flat([-59.0, -59.0], whole_db=-50.0)
    # Block 2: only b is active, so it counts against the ratio.
    assert (pair(a, b) == 0.5).all()


def test_a_region_more_than_12_db_below_the_tracks_loudest_is_not_active() -> None:
    blocks = np.full((len(REGIONS), 3), -40.0)
    whole = np.full(len(REGIONS), -40.0)
    whole[R63] = -27.0  # the loudest region; every other is 13 dB below it
    quiet_elsewhere = RegionLevels(blocks_db=blocks, whole_file_db=whole)
    loud = flat([-40.0, -40.0, -40.0])
    ratios = pair(quiet_elsewhere, loud)
    assert ratios[R63] == 1.0
    # Elsewhere quiet_elsewhere's blocks are above the floor but never prominent, so never active.
    assert np.isnan(np.delete(ratios, R63)).all()


def test_none_when_either_track_is_never_active_in_the_region() -> None:
    a = flat([-20.0, -20.0])
    never = flat([-80.0, -80.0], whole_db=-80.0)
    assert np.isnan(pair(a, never)).all()
    nan_blocks = RegionLevels(
        blocks_db=np.full((len(REGIONS), 2), np.nan), whole_file_db=np.full(len(REGIONS), np.nan)
    )
    assert np.isnan(pair(a, nan_blocks)).all()


# --- gain_db (Decision 8) --------------------------------------------------------------------


def test_gain_db_is_applied_before_comparing() -> None:
    noise = levels(band_noise())
    assert pair(noise, noise)[R63] == 1.0
    assert pair(noise, noise, gains=(0.0, -20.0))[R63] == 0.0
    assert pair(noise, noise, gains=(-3.0, -3.0))[R63] == 1.0


def test_gain_db_moves_blocks_across_the_floor() -> None:
    a = flat([-55.0, -55.0])
    assert (pair(a, a) == 1.0).all()
    assert np.isnan(pair(a, a, gains=(-10.0, -10.0))).all()


def test_gains_default_to_zero() -> None:
    a, b = flat([-20.0, -24.0]), flat([-22.0, -40.0])
    np.testing.assert_array_equal(
        overlap_ratios([a, b]), overlap_ratios([a, b], gains_db=[0.0, 0.0])
    )


def test_gains_must_match_the_tracks() -> None:
    a = flat([-20.0])
    with pytest.raises(ValueError, match="gain"):
        overlap_ratios([a, a], gains_db=[0.0])


# --- shape -----------------------------------------------------------------------------------


def test_the_matrix_is_tracks_by_tracks_by_regions_with_nan_on_the_diagonal() -> None:
    tracks = [flat([-20.0 - i, -21.0]) for i in range(4)]
    ratios = overlap_ratios(tracks)
    assert ratios.shape == (4, 4, len(REGIONS))
    assert np.isnan(ratios[np.arange(4), np.arange(4)]).all()


def test_fewer_than_two_tracks_give_an_empty_relation() -> None:
    assert overlap_ratios([]).shape == (0, 0, len(REGIONS))
    assert np.isnan(overlap_ratios([flat([-20.0])])).all()


def test_tracks_must_have_the_same_blocks() -> None:
    with pytest.raises(ValueError, match="blocks"):
        overlap_ratios([flat([-20.0]), flat([-20.0, -20.0])])


def test_masking_for_16_tracks_of_30_s_takes_under_1_s() -> None:
    rng = np.random.default_rng(0)
    blocks = 300  # 30 s of 100 ms blocks
    tracks = [
        RegionLevels(
            blocks_db=rng.uniform(-80.0, -10.0, (len(REGIONS), blocks)),
            whole_file_db=rng.uniform(-30.0, -10.0, len(REGIONS)),
        )
        for _ in range(16)
    ]
    start = time.perf_counter()
    overlap_ratios(tracks, gains_db=list(rng.uniform(-6.0, 6.0, 16)))
    assert time.perf_counter() - start < 1.0
