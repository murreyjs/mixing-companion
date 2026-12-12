"""The loudness measurement: identity, K-weighting, block timing and gates (F4 plan Phase 3)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from numpy.typing import NDArray
from scipy.signal import sosfreqz  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from mixcompanion.audio import Audio
from mixcompanion.measures import REGISTRY, measure_versions
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import (
    BS1770_48K_SOS,
    LOUDNESS,
    LoudnessResult,
    bilinear_k_weighting_sos,
    k_weighting_sos,
)

RATE = 48_000
# BS.1770-4 Table 1 (high shelf) and Table 2 (RLB high-pass), at 48 kHz.
TABLE_SHELF = (
    [1.53512485958697, -2.69169618940638, 1.19839281085285],
    [1.0, -1.69065929318241, 0.73248077421585],
)
TABLE_HIGHPASS = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])
CHECK_HZ = np.array([20.0, 40.0, 100.0, 500.0, 1000.0, 1500.0, 2000.0, 4000.0, 10_000.0])


def stereo_sine(segments: list[tuple[float, float]], rate: int = RATE) -> Audio:
    gains = np.concatenate([np.full(round(s * rate), 10 ** (db / 20)) for s, db in segments])
    signal = gains * np.sin(2 * np.pi * 1000.0 * np.arange(len(gains)) / rate)
    return Audio(samples=np.stack([signal, signal], axis=1), sample_rate=rate)


def response_db(sos: NDArray[np.float64], rate: int) -> NDArray[np.float64]:
    _, h = sosfreqz(sos, worN=CHECK_HZ, fs=rate)  # pyright: ignore[reportUnknownVariableType]
    return 20 * np.log10(np.abs(np.asarray(h, dtype=np.complex128)))  # pyright: ignore[reportUnknownArgumentType]


def test_loudness_is_named_versioned_and_registered_after_crest() -> None:
    assert LOUDNESS.name == "loudness"
    assert LOUDNESS.version == "0.1.0"
    assert REGISTRY.index(LOUDNESS) == REGISTRY.index(CREST) + 1
    assert "loudness" in measure_versions()


def test_48k_uses_the_bs1770_table() -> None:
    want = np.array([[*TABLE_SHELF[0], *TABLE_SHELF[1]], [*TABLE_HIGHPASS[0], *TABLE_HIGHPASS[1]]])
    np.testing.assert_array_equal(BS1770_48K_SOS, want)
    np.testing.assert_array_equal(k_weighting_sos(RATE), want)


def test_bilinear_derivation_reproduces_the_table_at_48k() -> None:
    derived = response_db(bilinear_k_weighting_sos(RATE), RATE)
    table = response_db(BS1770_48K_SOS, RATE)
    np.testing.assert_allclose(derived, table, atol=0.001)


@pytest.mark.parametrize("rate", [44_100, 88_200, 96_000, 192_000])
def test_other_rates_match_the_48k_response(rate: int) -> None:
    np.testing.assert_allclose(
        response_db(k_weighting_sos(rate), rate), response_db(BS1770_48K_SOS, RATE), atol=0.05
    )


@pytest.mark.parametrize(
    ("seconds", "rate", "momentary", "short_term"),
    [
        (1.0, 48_000, 7, 0),
        (3.0, 48_000, 27, 1),
        (3.25, 48_000, 29, 3),
        (1.0, 44_100, 7, 0),
        (0.399, 48_000, 0, 0),
        (0.4, 48_000, 1, 0),
    ],
)
def test_series_have_one_value_per_full_window_at_a_100ms_hop(
    seconds: float, rate: int, momentary: int, short_term: int
) -> None:
    result = LOUDNESS.measure(stereo_sine([(seconds, -20.0)], rate))
    assert len(result.momentary_lufs) == momentary
    assert len(result.short_term_lufs) == short_term


def test_channels_sum_with_weight_one() -> None:
    stereo = stereo_sine([(2.0, -20.0)])
    mono = Audio(samples=stereo.samples[:, :1].copy(), sample_rate=RATE)
    s = LOUDNESS.measure(stereo).integrated_lufs
    m = LOUDNESS.measure(mono).integrated_lufs
    assert s is not None and m is not None
    assert math.isclose(s - m, 10 * math.log10(2), abs_tol=1e-9)


def test_everything_below_the_absolute_gate_gives_none_but_keeps_the_series() -> None:
    result = LOUDNESS.measure(stereo_sine([(4.0, -78.0)]))
    assert result.integrated_lufs is None
    assert result.short_term_lufs_max is None
    for value in (*result.momentary_lufs, *result.short_term_lufs):
        assert value is not None and math.isclose(value, -78.0, abs_tol=0.1)


def test_relative_gate_drops_blocks_more_than_10_lu_down() -> None:
    # 2 s at -20 then 2 s at -40. Of the 37 blocks, 17 are all -20, three straddle the step (with
    # 3/4, 1/2 and 1/4 of their power share at -20, all above the relative gate) and 17 are all
    # -40 (gated). Mean power of the kept blocks: (17 + 0.75 + 0.5 + 0.25) / 20 · 0.01.
    result = LOUDNESS.measure(stereo_sine([(2.0, -20.0), (2.0, -40.0)]))
    want = 10 * math.log10((17 + 0.75 + 0.5 + 0.25) / 20 * 0.01)
    assert result.integrated_lufs is not None
    assert math.isclose(result.integrated_lufs, want, abs_tol=0.1)


def test_empty_audio_gives_none_and_empty_series() -> None:
    result = LOUDNESS.measure(Audio(samples=np.zeros((0, 2)), sample_rate=RATE))
    assert result == LoudnessResult(None, None, (), ())


def test_results_are_plain_floats_and_tuples() -> None:
    result = LOUDNESS.measure(stereo_sine([(3.0, -20.0)]))
    assert type(result.integrated_lufs) is float
    assert type(result.short_term_lufs_max) is float
    assert type(result.momentary_lufs) is tuple and type(result.short_term_lufs) is tuple
    assert all(type(v) is float for v in (*result.momentary_lufs, *result.short_term_lufs))
