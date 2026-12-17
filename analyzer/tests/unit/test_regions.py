"""The ten octave regions built from `BANDS` and region energies (F5 plan Phase 2, goals.md REQ-3
and Decision 3)."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from mixcompanion.audio import Audio
from mixcompanion.measures.bands import BANDS, SILENCE_MEAN_SQUARE, band_blocks
from mixcompanion.measures.regions import REGIONS, Region, region_energies_db

RATE = 48_000
LABELS = ["31.5", "63", "125", "250", "500", "1000", "2000", "4000", "8000", "16000"]
EDGES_HZ = [
    (17.8, 44.7),
    (44.7, 89.1),
    (89.1, 177.8),
    (177.8, 354.8),
    (354.8, 707.9),
    (707.9, 1412.5),
    (1412.5, 2818.4),
    (2818.4, 5623.4),
    (5623.4, 11220.2),
    (11220.2, 22387.2),
]


def sine(freq: float, rate: int = RATE, seconds: float = 1.0) -> Audio:
    t = np.arange(round(seconds * rate)) / rate
    return Audio(samples=np.sin(2 * np.pi * freq * t)[:, np.newaxis], sample_rate=rate)


def test_there_are_ten_regions_labeled_by_iso_octave_center() -> None:
    assert [region.label for region in REGIONS] == LABELS
    assert all(isinstance(region, Region) for region in REGIONS)


def test_regions_cover_all_31_bands_exactly_once_in_order() -> None:
    indices = [i for region in REGIONS for i in region.band_indices]
    assert indices == list(range(len(BANDS)))


def test_the_lowest_region_has_four_bands_and_the_rest_three() -> None:
    assert REGIONS[0].band_indices == (0, 1, 2, 3)
    assert all(len(region.band_indices) == 3 for region in REGIONS[1:])


def test_each_region_is_named_for_its_middle_band() -> None:
    for region in REGIONS[1:]:
        assert BANDS[region.band_indices[1]].label == region.label


def test_region_edges_are_its_outer_band_edges() -> None:
    for region, (low, high) in zip(REGIONS, EDGES_HZ, strict=True):
        assert region.low_hz == BANDS[region.band_indices[0]].low_hz
        assert region.high_hz == BANDS[region.band_indices[-1]].high_hz
        assert (round(region.low_hz, 1), round(region.high_hz, 1)) == (low, high)


def test_adjacent_regions_share_an_edge() -> None:
    for lower, upper in itertools.pairwise(REGIONS):
        assert lower.high_hz == pytest.approx(upper.low_hz, rel=1e-12)


def test_region_energy_is_the_log_of_the_summed_band_mean_squares() -> None:
    band_ms = np.arange(1, len(BANDS) + 1, dtype=np.float64) * 1e-3
    energies = region_energies_db(band_ms)
    assert energies.shape == (len(REGIONS),)
    for region, energy in zip(REGIONS, energies, strict=True):
        expected = 10 * math.log10(sum(band_ms[i] for i in region.band_indices))
        assert energy == pytest.approx(expected, abs=1e-12)


def test_region_energies_work_per_block() -> None:
    band_ms = np.full((len(BANDS), 4), 1e-3)
    energies = region_energies_db(band_ms)
    assert energies.shape == (len(REGIONS), 4)
    np.testing.assert_allclose(energies[0], 10 * math.log10(4e-3))
    np.testing.assert_allclose(energies[1:], 10 * math.log10(3e-3))


@pytest.mark.parametrize("region_index", range(len(REGIONS)))
def test_a_sine_at_a_region_center_lands_in_that_region(region_index: int) -> None:
    region = REGIONS[region_index]
    middle = BANDS[region.band_indices[len(region.band_indices) // 2]]
    whole = band_blocks(sine(middle.center_hz)).whole_file
    energies = region_energies_db(whole)
    assert int(np.nanargmax(energies)) == region_index
    # A full-scale sine has mean square 0.5 (-3.01 dB); its region holds nearly all of it.
    assert energies[region_index] == pytest.approx(-3.0103, abs=0.5)


def test_bands_above_nyquist_leave_a_region_partly_or_fully_none() -> None:
    # At 22.05 kHz the cut is 11 014 Hz: the 12.5k-20k region has no filters at all, and the
    # 8000 region keeps its 6300 and 8000 bands and the cut 10 kHz band.
    noise = np.random.Generator(np.random.PCG64(0)).standard_normal((22_050, 1)) * 0.1
    whole = band_blocks(Audio(samples=noise, sample_rate=22_050)).whole_file
    energies = region_energies_db(whole)
    assert math.isnan(energies[-1])
    assert not np.isnan(energies[:-1]).any()

    # A region partly above the cut sums only the bands that have filters.
    partial = whole.copy()
    partial[REGIONS[-2].band_indices[-1]] = np.nan
    expected = 10 * math.log10(sum(whole[i] for i in REGIONS[-2].band_indices[:-1]))
    assert region_energies_db(partial)[-2] == pytest.approx(expected, abs=1e-12)


def test_a_region_below_the_silence_floor_is_none() -> None:
    band_ms = np.full(len(BANDS), SILENCE_MEAN_SQUARE / 10)
    band_ms[REGIONS[3].band_indices[0]] = 1e-3
    energies = region_energies_db(band_ms)
    assert energies[3] == pytest.approx(-30.0, abs=1e-9)
    assert np.isnan(np.delete(energies, 3)).all()


def test_region_is_a_frozen_value() -> None:
    with pytest.raises(AttributeError):
        REGIONS[0].label = "x"  # type: ignore[misc]
