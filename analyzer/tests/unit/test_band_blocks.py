"""Per-block band energies from the same filtering pass as the whole-file values (F5 plan Phase 2,
goals.md REQ-2 and Decision 5)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from mixcompanion.audio import Audio
from mixcompanion.measures.bands import BAND_ENERGIES, BANDS, BandBlocks, band_blocks
from mixcompanion.measures.loudness import HOP_SECONDS

RATE = 48_000
HOP = round(RATE * HOP_SECONDS)  # 4800 frames


def noise(frames: int, channels: int = 2, rate: int = RATE, seed: int = 0) -> Audio:
    rng = np.random.Generator(np.random.PCG64(seed))
    return Audio(samples=0.25 * rng.standard_normal((frames, channels)), sample_rate=rate)


def test_blocks_are_one_hop_long_with_one_row_per_band() -> None:
    blocks = band_blocks(noise(10 * HOP))
    assert isinstance(blocks, BandBlocks)
    assert blocks.block_frames == HOP
    assert blocks.mean_squares.shape == (len(BANDS), 10)
    assert blocks.whole_file.shape == (len(BANDS),)
    np.testing.assert_array_equal(blocks.lengths, np.full(10, HOP))


def test_the_block_length_follows_the_sample_rate() -> None:
    assert band_blocks(noise(4410, rate=44_100)).block_frames == 4410


def test_a_partial_last_block_is_kept_with_its_true_length() -> None:
    blocks = band_blocks(noise(3 * HOP + 1000))
    assert blocks.mean_squares.shape == (len(BANDS), 4)
    np.testing.assert_array_equal(blocks.lengths, [HOP, HOP, HOP, 1000])


def test_audio_shorter_than_a_block_is_one_partial_block() -> None:
    blocks = band_blocks(noise(5))
    np.testing.assert_array_equal(blocks.lengths, [5])


@pytest.mark.parametrize("channels", [1, 2])
def test_empty_audio_has_no_blocks_and_silent_whole_file(channels: int) -> None:
    blocks = band_blocks(Audio(samples=np.zeros((0, channels)), sample_rate=RATE))
    assert blocks.mean_squares.shape == (len(BANDS), 0)
    assert blocks.lengths.shape == (0,)
    np.testing.assert_array_equal(blocks.whole_file, np.zeros(len(BANDS)))


@pytest.mark.parametrize("frames", [HOP, 7 * HOP, 7 * HOP + 1, 7 * HOP + 2399])
@pytest.mark.parametrize("channels", [1, 2])
def test_whole_file_is_the_length_weighted_mean_of_the_blocks(frames: int, channels: int) -> None:
    blocks = band_blocks(noise(frames, channels))
    weighted = (blocks.mean_squares * blocks.lengths).sum(axis=1) / blocks.lengths.sum()
    np.testing.assert_allclose(weighted, blocks.whole_file, rtol=1e-9)


def test_whole_file_mean_squares_give_the_measured_band_energies_exactly() -> None:
    audio = noise(5 * HOP + 123)
    blocks = band_blocks(audio)
    for entry, mean_square in zip(
        BAND_ENERGIES.measure(audio).energies, blocks.whole_file, strict=True
    ):
        assert entry.energy_db == 10 * math.log10(mean_square)


def test_a_block_is_the_mean_over_its_frames_and_channels() -> None:
    # A 1 kHz burst only in the third block of the left channel: that block holds all the energy.
    samples = np.zeros((5 * HOP, 2))
    t = np.arange(HOP) / RATE
    samples[2 * HOP : 3 * HOP, 0] = np.sin(2 * np.pi * BANDS[17].center_hz * t)
    blocks = band_blocks(Audio(samples=samples, sample_rate=RATE))
    row = blocks.mean_squares[17]
    # 0.5 for the sine, halved by the silent channel, less a little lost to the filter's start-up.
    assert row[2] == pytest.approx(0.25, rel=0.05)
    assert row[0] == 0.0 and row[1] == 0.0  # the filter is causal and starts from zero state
    assert row[3] < row[2] * 0.05  # only the filter's ring-out (~2% at 1 kHz) spills over
    assert row[4] < row[2] * 1e-12


def test_bands_without_a_filter_are_nan_in_every_block_and_the_whole_file() -> None:
    blocks = band_blocks(noise(3 * HOP, rate=32_000))
    assert np.isnan(blocks.mean_squares[-1]).all()
    assert math.isnan(blocks.whole_file[-1])
    assert not np.isnan(blocks.mean_squares[:-1]).any()
