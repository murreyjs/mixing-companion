"""Band energies against spectral shapes with known answers (F4 plan Phase 4, Decision 2).

These checks compare bands with each other, which the per-field harness can't express:

- a sine at a band center leaves the bands two away at least 30 dB lower;
- pink noise (equal energy per third octave) is flat within ±1 dB from 25 Hz to 16 kHz;
- white noise (energy proportional to bandwidth) rises 1 dB per band, fitted from 100 Hz to
  16 kHz, where each band holds enough noise for a stable estimate;
- the lowest bands stay stable at high sample rates, where their filters are narrowest relative
  to the rate.
"""

from __future__ import annotations

import numpy as np
import pytest

from mixcompanion.audio import Audio, read_audio
from mixcompanion.measures.bands import BAND_ENERGIES, BANDS
from tests.golden.harness import AUDIO_DIR

LABELS = [band.label for band in BANDS]


def _energies(case: str) -> list[float | None]:
    audio = read_audio(AUDIO_DIR / f"{case}.wav")
    return [e.energy_db for e in BAND_ENERGIES.measure(audio).energies]


def _finite(values: list[float | None]) -> np.ndarray:
    assert all(v is not None for v in values), values
    return np.array(values, dtype=np.float64)


@pytest.mark.parametrize("label", ["63", "1000", "8000"])
def test_a_tone_leaves_bands_two_away_30_db_lower(label: str) -> None:
    energies = _finite(_energies("tones_63_1k_8k_m12dbfs"))
    i = LABELS.index(label)
    assert energies[i - 2] <= energies[i] - 30.0, (LABELS[i - 2], energies[i - 2], energies[i])
    assert energies[i + 2] <= energies[i] - 30.0, (LABELS[i + 2], energies[i + 2], energies[i])


def test_pink_noise_is_flat_from_25_hz_to_16_khz() -> None:
    energies = _finite(_energies("pink_noise_stereo_m20dbfs"))
    lo, hi = LABELS.index("25"), LABELS.index("16000") + 1
    deviation = energies[lo:hi] - energies[lo:hi].mean()
    assert np.max(np.abs(deviation)) <= 1.0, dict(
        zip(LABELS[lo:hi], np.round(deviation, 2).tolist(), strict=True)
    )


def test_white_noise_rises_one_db_per_band() -> None:
    energies = _finite(_energies("white_noise_m20dbfs"))
    lo, hi = LABELS.index("100"), LABELS.index("16000")
    slope = np.polyfit(np.arange(lo, hi + 1), energies[lo : hi + 1], 1)[0]
    assert abs(slope - 1.0) <= 0.1, slope


@pytest.mark.parametrize("rate", [96_000, 192_000])
@pytest.mark.parametrize("label", ["20", "25"])
def test_lowest_bands_are_stable_at_high_rates(rate: int, label: str) -> None:
    band = BANDS[LABELS.index(label)]
    t = np.arange(4 * rate) / rate
    signal = np.sin(2 * np.pi * band.center_hz * t)
    audio = Audio(samples=signal[:, np.newaxis], sample_rate=rate)
    energy = BAND_ENERGIES.measure(audio).energy(label)
    assert energy is not None
    assert abs(energy - (-3.0103)) <= 0.5, energy
