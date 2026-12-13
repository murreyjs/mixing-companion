"""Band energies in 31 third-octave bands (F4 REQ-5, goals.md Decisions 1 and 2). Version 0.1.0.

This docstring is the spec for any native port (ADR-005). `BANDS` is the shared band layout:
F5 (masking, reference deltas) and F11 (feature frames) import it rather than copy it.

- **Bands:** the 31 ISO 266 third-octave bands from 20 Hz to 20 kHz. Band `n` (n = -17…13)
  has the base-10 exact center `1000·10^(n/10)` and edges `center·10^(±1/20)`, so adjacent bands
  share an edge. Each is labeled with its ISO 266 nominal center ("20", "25", "31.5", … "20000").
- **Filters:** one 6th-order Butterworth band-pass per band (`scipy.signal.butter(3, [low, high],
  "bandpass", output="sos", fs=rate)`, three second-order sections, -3 dB at both edges), designed
  once per sample rate and run from zero state over each channel. A band's upper edge is cut to
  `NYQUIST_CUT·rate/2`. A band whose lower edge is at or above that cut has no filter.
- **Energy:** `10·log10(mean(y²))` in dBFS, the mean over all samples of all channels of the
  filtered signal (channels pooled, Decision 1), over the whole file. A full-scale sine at a band
  center reads -3.01 dB. Leading silence lowers every band by the length ratio, as for RMS
  (Decision 4). `energy_db` is None when the band has no filter, the audio is empty, or the mean
  square is below `SILENCE_MEAN_SQUARE` (-200 dBFS).
- **Reported edges:** `low_hz` and `high_hz` are the filter's edges (the upper one after the cut)
  rounded to 0.1 Hz. A band without a filter reports its table edges.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cache

import numpy as np
from numpy.typing import NDArray
from scipy.signal import (  # pyright: ignore[reportMissingTypeStubs]
    butter,  # pyright: ignore[reportUnknownVariableType]
    sosfilt,  # pyright: ignore[reportUnknownVariableType]
)

from mixcompanion.audio import Audio

NYQUIST_CUT = 0.999
SILENCE_MEAN_SQUARE = 1e-20
FILTER_ORDER = 3  # per edge; the band-pass is twice this
_ISO_266_LABELS = (
    "20", "25", "31.5", "40", "50", "63", "80", "100", "125", "160", "200",
    "250", "315", "400", "500", "630", "800", "1000", "1250", "1600", "2000",
    "2500", "3150", "4000", "5000", "6300", "8000", "10000", "12500", "16000", "20000",
)  # fmt: skip


@dataclass(frozen=True)
class Band:
    """One third-octave band: its ISO 266 label and nominal center, and its exact center and
    edges in Hz."""

    label: str
    nominal_hz: float
    center_hz: float
    low_hz: float
    high_hz: float


def _band(n: int, label: str) -> Band:
    center = 1000 * 10 ** (n / 10)
    return Band(
        label=label,
        nominal_hz=float(label),
        center_hz=center,
        low_hz=center * 10 ** (-1 / 20),
        high_hz=center * 10 ** (1 / 20),
    )


BANDS: tuple[Band, ...] = tuple(
    _band(n, label) for n, label in zip(range(-17, 14), _ISO_266_LABELS, strict=True)
)
"""The shared 31-band layout, lowest first."""


def _upper_edge(band: Band, sample_rate: int) -> float:
    return min(band.high_hz, NYQUIST_CUT * sample_rate / 2)


@cache
def band_sos(sample_rate: int) -> tuple[NDArray[np.float64] | None, ...]:
    """Each band's band-pass filter at `sample_rate` as second-order sections, or None for a band
    entirely above the cut. Designed once per rate."""
    filters: list[NDArray[np.float64] | None] = []
    for band in BANDS:
        high = _upper_edge(band, sample_rate)
        if band.low_hz >= high:
            filters.append(None)
            continue
        sos = butter(  # pyright: ignore[reportUnknownVariableType]
            FILTER_ORDER, [band.low_hz, high], "bandpass", output="sos", fs=sample_rate
        )
        filters.append(np.asarray(sos, dtype=np.float64))  # pyright: ignore[reportUnknownArgumentType]
    return tuple(filters)


@dataclass(frozen=True)
class BandEnergy:
    band: Band
    low_hz: float
    high_hz: float
    energy_db: float | None


@dataclass(frozen=True)
class BandEnergiesResult:
    energies: tuple[BandEnergy, ...]

    def energy(self, label: str) -> float | None:
        """The energy of the band labeled `label` ("31.5", "1000", …). KeyError if none is."""
        for entry in self.energies:
            if entry.band.label == label:
                return entry.energy_db
        raise KeyError(label)


def _energy_db(sos: NDArray[np.float64], samples: NDArray[np.float64]) -> float | None:
    if samples.size == 0:
        return None
    filtered = np.asarray(
        sosfilt(sos, samples, axis=0),  # pyright: ignore[reportUnknownArgumentType]
        dtype=np.float64,
    )
    mean_square = float(np.mean(np.square(filtered)))
    return 10 * math.log10(mean_square) if mean_square >= SILENCE_MEAN_SQUARE else None


@dataclass(frozen=True)
class BandEnergies:
    name: str = "bands"
    version: str = "0.1.0"

    def measure(self, audio: Audio) -> BandEnergiesResult:
        entries: list[BandEnergy] = []
        for band, sos in zip(BANDS, band_sos(audio.sample_rate), strict=True):
            if sos is None:
                entries.append(
                    BandEnergy(band, round(band.low_hz, 1), round(band.high_hz, 1), None)
                )
                continue
            entries.append(
                BandEnergy(
                    band,
                    round(band.low_hz, 1),
                    round(_upper_edge(band, audio.sample_rate), 1),
                    _energy_db(sos, audio.samples),
                )
            )
        return BandEnergiesResult(tuple(entries))


BAND_ENERGIES = BandEnergies()
