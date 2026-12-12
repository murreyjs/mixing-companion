"""The band energy measurement: the shared band table, filters and edge cases (F4 plan Phase 4)."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest
from numpy.typing import NDArray
from scipy.signal import sosfreqz  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from mixcompanion.audio import Audio
from mixcompanion.measures import REGISTRY, measure_versions
from mixcompanion.measures.bands import (
    BAND_ENERGIES,
    BANDS,
    NYQUIST_CUT,
    SILENCE_MEAN_SQUARE,
    Band,
    band_sos,
)
from mixcompanion.measures.loudness import LOUDNESS

RATE = 48_000
ISO_266_LABELS = [
    "20", "25", "31.5", "40", "50", "63", "80", "100", "125", "160", "200",
    "250", "315", "400", "500", "630", "800", "1000", "1250", "1600", "2000",
    "2500", "3150", "4000", "5000", "6300", "8000", "10000", "12500", "16000", "20000",
]  # fmt: skip


def response_db(sos: NDArray[np.float64], freqs: list[float], rate: int) -> NDArray[np.float64]:
    _, h = sosfreqz(sos, worN=np.array(freqs), fs=rate)  # pyright: ignore[reportUnknownVariableType]
    return 20 * np.log10(np.abs(np.asarray(h, dtype=np.complex128)))  # pyright: ignore[reportUnknownArgumentType]


def sine(freq: float, rate: int = RATE, seconds: float = 1.0, peak: float = 1.0) -> Audio:
    t = np.arange(round(seconds * rate)) / rate
    return Audio(samples=(peak * np.sin(2 * np.pi * freq * t))[:, np.newaxis], sample_rate=rate)


def test_bands_is_named_versioned_and_registered_after_loudness() -> None:
    assert BAND_ENERGIES.name == "bands"
    assert BAND_ENERGIES.version == "0.1.0"
    assert REGISTRY.index(BAND_ENERGIES) == REGISTRY.index(LOUDNESS) + 1
    assert "bands" in measure_versions()


def test_the_table_has_the_31_iso_266_third_octave_bands() -> None:
    assert [band.label for band in BANDS] == ISO_266_LABELS
    assert [band.nominal_hz for band in BANDS] == [float(label) for label in ISO_266_LABELS]


def test_centers_are_base_10_exact_and_edges_a_sixth_decade_apart() -> None:
    for n, band in zip(range(-17, 14), BANDS, strict=True):
        assert band.center_hz == pytest.approx(1000 * 10 ** (n / 10), rel=1e-12)
        assert band.low_hz == pytest.approx(band.center_hz * 10 ** (-1 / 20), rel=1e-12)
        assert band.high_hz == pytest.approx(band.center_hz * 10 ** (1 / 20), rel=1e-12)


def test_adjacent_bands_share_an_edge() -> None:
    for lower, upper in itertools.pairwise(BANDS):
        assert lower.high_hz == pytest.approx(upper.low_hz, rel=1e-12)


def test_band_is_a_frozen_value() -> None:
    band = BANDS[0]
    assert isinstance(band, Band)
    with pytest.raises(AttributeError):
        band.label = "x"  # type: ignore[misc]


def test_filters_are_designed_once_per_rate() -> None:
    assert band_sos(RATE) is band_sos(RATE)
    assert band_sos(RATE) is not band_sos(44_100)
    assert len(band_sos(RATE)) == 31


def test_each_filter_is_a_6th_order_butterworth_band_pass_on_its_band() -> None:
    for band, sos in zip(BANDS, band_sos(RATE), strict=True):
        assert sos is not None
        assert sos.shape == (3, 6)  # 6th order: three second-order sections
        at = response_db(sos, [band.low_hz, band.center_hz, band.high_hz], RATE)
        np.testing.assert_allclose(at, [-3.0103, 0.0, -3.0103], atol=0.01, err_msg=band.label)


def test_the_upper_edge_is_cut_just_below_nyquist() -> None:
    rate = 44_100
    top = band_sos(rate)[-1]
    assert top is not None
    cut = NYQUIST_CUT * rate / 2
    assert response_db(top, [cut], rate)[0] == pytest.approx(-3.0103, abs=0.05)


def test_bands_entirely_above_nyquist_have_no_filter() -> None:
    filters = band_sos(32_000)
    assert filters[-1] is None  # 20 kHz band: lower edge 17.8 kHz is above 16 kHz
    assert all(sos is not None for sos in filters[:-1])


def test_a_full_scale_sine_at_a_band_center_reads_minus_3_db_in_its_band() -> None:
    band = BANDS[ISO_266_LABELS.index("1000")]
    result = BAND_ENERGIES.measure(sine(band.center_hz))
    energy = result.energy("1000")
    assert energy == pytest.approx(-3.0103, abs=0.05)


def test_result_has_31_bands_in_table_order_with_reported_edges() -> None:
    result = BAND_ENERGIES.measure(sine(1000.0))
    assert len(result.energies) == 31
    for entry, band in zip(result.energies, BANDS, strict=True):
        assert entry.band is band
        assert entry.low_hz == round(band.low_hz, 1)
        assert entry.high_hz == round(band.high_hz, 1)


def test_reported_upper_edge_is_the_cut_edge() -> None:
    result = BAND_ENERGIES.measure(sine(1000.0, rate=44_100))
    assert result.energies[-1].high_hz == round(NYQUIST_CUT * 44_100 / 2, 1)
    assert result.energies[-1].energy_db is not None


def test_bands_above_nyquist_report_their_table_edges_and_no_energy() -> None:
    result = BAND_ENERGIES.measure(sine(1000.0, rate=32_000))
    top = result.energies[-1]
    assert (top.low_hz, top.high_hz, top.energy_db) == (
        round(BANDS[-1].low_hz, 1),
        round(BANDS[-1].high_hz, 1),
        None,
    )


def test_energy_looks_up_by_label() -> None:
    result = BAND_ENERGIES.measure(sine(1000.0))
    assert result.energy("1000") == result.energies[ISO_266_LABELS.index("1000")].energy_db
    with pytest.raises(KeyError):
        result.energy("999")


def test_channels_are_pooled_as_one_mean_square() -> None:
    mono = sine(1000.0)
    one_sided = Audio(
        samples=np.concatenate([mono.samples, np.zeros_like(mono.samples)], axis=1),
        sample_rate=RATE,
    )
    a = BAND_ENERGIES.measure(mono).energy("1000")
    b = BAND_ENERGIES.measure(one_sided).energy("1000")
    assert a is not None and b is not None
    assert b - a == pytest.approx(-10 * math.log10(2), abs=1e-9)


def test_band_energy_below_the_silence_floor_is_none() -> None:
    # A mean square of 1e-21 in every band: well below SILENCE_MEAN_SQUARE (1e-20).
    assert SILENCE_MEAN_SQUARE == 1e-20
    result = BAND_ENERGIES.measure(sine(1000.0, peak=1e-11))
    assert all(e.energy_db is None for e in result.energies)


@pytest.mark.parametrize("frames", [0, 1, 5])
@pytest.mark.parametrize("channels", [1, 2])
def test_silence_and_empty_audio_give_none_in_every_band(frames: int, channels: int) -> None:
    result = BAND_ENERGIES.measure(Audio(samples=np.zeros((frames, channels)), sample_rate=RATE))
    assert len(result.energies) == 31
    assert all(e.energy_db is None for e in result.energies)
