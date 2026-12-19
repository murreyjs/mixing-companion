"""Ten octave regions built from the shared band table (F5 REQ-3, goals.md Decision 3).

This docstring is the spec for any native port (ADR-005). Findings and the default summary use
regions, never single third-octave bands, so a fix that moves the worst third-octave band to its
neighbor keeps the finding's key.

- **Regions:** ten groups of adjacent bands from `BANDS`, labeled by their ISO octave center:
  "31.5" holds the 20, 25, 31.5 and 40 Hz bands; "63" through "16000" each hold three bands, the
  labeled band and its two neighbors ("16000" is 12.5k, 16k and 20k). Every band is in exactly one
  region. A region's `low_hz` and `high_hz` are the table edges of its outer bands (17.8-44.7 Hz
  up to 11 220.2-22 387.2 Hz), not the Nyquist-cut filter edges.
- **Region energy:** `10·log10` of the sum of the region's band mean squares (linear, as from
  `band_blocks`), over the bands that have a filter. It is None (NaN in arrays) when none of its
  bands has a filter or the sum is below `SILENCE_MEAN_SQUARE`. The same rule applies to
  whole-file and per-block mean squares.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from mixcompanion.measures.bands import BANDS, SILENCE_MEAN_SQUARE


@dataclass(frozen=True)
class Region:
    """One octave region: its label, the indices into `BANDS` it covers, and its outer edges."""

    label: str
    band_indices: tuple[int, ...]
    low_hz: float
    high_hz: float


def _region(label: str, band_indices: tuple[int, ...]) -> Region:
    return Region(
        label=label,
        band_indices=band_indices,
        low_hz=BANDS[band_indices[0]].low_hz,
        high_hz=BANDS[band_indices[-1]].high_hz,
    )


REGIONS: tuple[Region, ...] = (
    _region("31.5", (0, 1, 2, 3)),
    *(_region(BANDS[middle].label, (middle - 1, middle, middle + 1)) for middle in range(5, 31, 3)),
)
"""The ten octave regions, lowest first."""


def region_energies_db(band_mean_squares: NDArray[np.float64]) -> NDArray[np.float64]:
    """Region energies in dB from band mean squares of shape (bands,) or (bands, blocks).

    Returns shape (regions,) or (regions, blocks), with NaN where a region has no energy."""
    filtered = ~np.isnan(band_mean_squares)
    values = np.nan_to_num(band_mean_squares, nan=0.0)
    sums = np.stack([values[list(r.band_indices)].sum(axis=0) for r in REGIONS])
    has_filter = np.stack([filtered[list(r.band_indices)].any(axis=0) for r in REGIONS])
    valid = has_filter & (sums >= SILENCE_MEAN_SQUARE)
    out = np.full(sums.shape, np.nan)
    np.log10(sums, out=out, where=valid)
    return np.where(valid, 10 * out, np.nan)
