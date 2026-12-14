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
- **Blocks (F5 Decision 5):** the same filtered signal also gives a mean square per block of
  `round(rate·HOP_SECONDS)` frames (the 100 ms loudness hop), pooled over the block's frames and
  all channels. A partial last block keeps its true length, so the whole-file mean square is the
  length-weighted mean of the block mean squares. The whole-file value is still computed directly,
  as above, so it is unchanged from F4. `band_blocks` returns both; a band without a filter is NaN.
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
from mixcompanion.measures.loudness import HOP_SECONDS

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


@dataclass(frozen=True)
class BandBlocks:
    """Band mean squares per block and for the whole file, from one filtering pass.

    `mean_squares` has shape (bands, blocks) and `whole_file` shape (bands,), both linear mean
    squares with NaN for a band without a filter. `lengths` holds each block's length in frames,
    which is `block_frames` except for a partial last block."""

    mean_squares: NDArray[np.float64]
    whole_file: NDArray[np.float64]
    block_frames: int
    lengths: NDArray[np.int64]


def _block_mean_squares(
    squared: NDArray[np.float64], block_frames: int, lengths: NDArray[np.int64]
) -> NDArray[np.float64]:
    """Mean of `squared` (frames, channels) over each block's frames and channels.

    `sosfilt` along axis 0 returns a column-major array, so the transpose (channels, frames) is
    contiguous and full blocks reshape without a copy."""
    frames, channels = squared.shape
    full = frames // block_frames
    by_channel = squared.T
    sums = np.empty(lengths.size)
    sums[:full] = (
        by_channel[:, : full * block_frames]
        .reshape(channels, full, block_frames)
        .sum(axis=2)
        .sum(axis=0)
    )
    if full < lengths.size:
        sums[full] = by_channel[:, full * block_frames :].sum()
    return sums / (lengths * channels)


def band_blocks(audio: Audio) -> BandBlocks:
    """Run the band filter bank once over `audio` and return per-block and whole-file mean
    squares."""
    samples = audio.samples
    frames = samples.shape[0]
    block_frames = round(audio.sample_rate * HOP_SECONDS)
    starts = np.arange(0, frames, block_frames, dtype=np.int64)
    lengths = np.minimum(block_frames, frames - starts)
    filters = band_sos(audio.sample_rate)
    mean_squares = np.full((len(BANDS), starts.size), np.nan)
    whole_file = np.full(len(BANDS), np.nan)
    for index, sos in enumerate(filters):
        if sos is None:
            continue
        if frames == 0:
            whole_file[index] = 0.0
            continue
        squared = np.square(
            np.asarray(
                sosfilt(sos, samples, axis=0),  # pyright: ignore[reportUnknownArgumentType]
                dtype=np.float64,
            )
        )
        whole_file[index] = float(np.mean(squared))
        mean_squares[index] = _block_mean_squares(squared, block_frames, lengths)
    return BandBlocks(mean_squares, whole_file, block_frames, lengths)


def _to_db(mean_square: float) -> float | None:
    return 10 * math.log10(mean_square) if mean_square >= SILENCE_MEAN_SQUARE else None


def energies_from_blocks(blocks: BandBlocks, sample_rate: int) -> BandEnergiesResult:
    """The whole-file band energies from `band_blocks` output, so a caller that also needs the
    blocks runs the filter bank only once."""
    entries: list[BandEnergy] = []
    for band, sos, mean_square in zip(
        BANDS, band_sos(sample_rate), blocks.whole_file.tolist(), strict=True
    ):
        if sos is None:
            entries.append(BandEnergy(band, round(band.low_hz, 1), round(band.high_hz, 1), None))
            continue
        entries.append(
            BandEnergy(
                band,
                round(band.low_hz, 1),
                round(_upper_edge(band, sample_rate), 1),
                _to_db(mean_square),
            )
        )
    return BandEnergiesResult(tuple(entries))


@dataclass(frozen=True)
class BandEnergies:
    name: str = "bands"
    version: str = "0.1.0"

    def measure(self, audio: Audio) -> BandEnergiesResult:
        return energies_from_blocks(band_blocks(audio), audio.sample_rate)


BAND_ENERGIES = BandEnergies()
