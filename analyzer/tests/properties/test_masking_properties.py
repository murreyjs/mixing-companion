"""Invariants of the masking relation (F5 plan Phase 5, goals.md Decisions 6 and 8).

Levels are drawn directly as region energies per block, so the properties check the relation
itself rather than the filter bank. Blocks lie between -50 and 0 dB, so a common gain of up to
±9 dB keeps every block above the -60 dB floor, and some blocks are NaN (silent).
"""

from __future__ import annotations

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.typing import NDArray

from mixcompanion.measures.regions import REGIONS
from mixcompanion.relations.masking import WINDOW_DB, RegionLevels, overlap_ratios

MAX_COMMON_GAIN_DB = 9.0


def _random_levels(rng: np.random.Generator, blocks: int) -> RegionLevels:
    values = rng.uniform(-50.0, 0.0, (len(REGIONS), blocks))
    values[rng.random(values.shape) < 0.2] = np.nan
    whole = rng.uniform(-30.0, 0.0, len(REGIONS))
    return RegionLevels(blocks_db=values, whole_file_db=whole)


@st.composite
def level_sets(draw: st.DrawFn, tracks: int = 3) -> list[RegionLevels]:
    seed = draw(st.integers(min_value=0, max_value=2**32 - 1))
    blocks = draw(st.integers(min_value=1, max_value=40))
    rng = np.random.default_rng(seed)
    return [_random_levels(rng, blocks) for _ in range(tracks)]


def _same(a: NDArray[np.float64], b: NDArray[np.float64]) -> None:
    np.testing.assert_array_equal(a, b)  # NaN equals NaN here


@settings(max_examples=50, deadline=None)
@given(level_sets(), st.lists(st.floats(-6.0, 6.0), min_size=3, max_size=3))
def test_the_relation_is_symmetric_in_the_pair(
    tracks: list[RegionLevels], gains: list[float]
) -> None:
    ratios = overlap_ratios(tracks, gains_db=gains)
    _same(ratios, ratios.transpose(1, 0, 2))


@settings(max_examples=50, deadline=None)
@given(level_sets(), st.floats(-MAX_COMMON_GAIN_DB, MAX_COMMON_GAIN_DB))
def test_a_common_gain_leaves_the_ratio_unchanged_above_the_floor(
    tracks: list[RegionLevels], gain: float
) -> None:
    _same(overlap_ratios(tracks), overlap_ratios(tracks, gains_db=[gain] * len(tracks)))


@settings(max_examples=50, deadline=None)
@given(
    level_sets(tracks=1),
    st.floats(WINDOW_DB + 0.01, 9.0),
    st.booleans(),
)
def test_a_gain_that_separates_two_copies_by_more_than_the_window_ends_their_overlap(
    tracks: list[RegionLevels], separation: float, up: bool
) -> None:
    (track,) = tracks
    together = overlap_ratios([track, track])[0, 1]
    gains = [separation, 0.0] if up else [0.0, -separation]
    apart = overlap_ratios([track, track], gains_db=gains)[0, 1]
    defined = ~np.isnan(together)
    assert (together[defined] == 1.0).all()
    _same(np.isnan(apart), ~defined)
    assert (apart[defined] == 0.0).all()


@settings(max_examples=50, deadline=None)
@given(level_sets(tracks=4))
def test_ratios_are_between_0_and_1(tracks: list[RegionLevels]) -> None:
    ratios = overlap_ratios(tracks)
    defined = ratios[~np.isnan(ratios)]
    assert ((defined >= 0.0) & (defined <= 1.0)).all()
