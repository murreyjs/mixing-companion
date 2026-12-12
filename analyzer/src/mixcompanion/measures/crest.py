"""Crest factor and level (F4 REQ-4, goals.md Decisions 1 and 4). Version 0.1.0.

This docstring is the spec for any native port (ADR-005).

- `peak_dbfs = 20·log10(max |x|)`: sample peak (no oversampling) over all samples of all channels.
- `rms_dbfs = 10·log10(mean(x²))`: mean square over all samples of all channels, over the whole
  file. Full scale is 1.0, so a full-scale sine has a peak of 0 dBFS and an RMS of -3.01 dBFS
  (no AES17 +3 dB).
- `crest_db = max(0, peak_dbfs - rms_dbfs)`. The peak is never below the RMS, so the clamp
  only removes rounding error (a constant-magnitude signal would otherwise give about -2e-16).

All three are None for digital silence and for an empty signal. Silence means the mean square is
exactly 0 in float64, which also covers samples so small (below about 1e-154) that their squares
underflow; no 32-bit float or integer file can hold such samples. Because RMS
covers the whole file, silence in the file lowers RMS and raises crest (Decision 4).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from mixcompanion.audio import Audio


@dataclass(frozen=True)
class CrestResult:
    peak_dbfs: float | None
    rms_dbfs: float | None
    crest_db: float | None


@dataclass(frozen=True)
class Crest:
    name: str = "crest"
    version: str = "0.1.0"

    def measure(self, audio: Audio) -> CrestResult:
        samples = audio.samples
        if samples.size == 0:
            return CrestResult(None, None, None)
        mean_square = float(np.mean(np.square(samples)))
        if mean_square == 0.0:
            return CrestResult(None, None, None)
        peak = float(np.max(np.abs(samples)))
        peak_dbfs = 20 * math.log10(peak)
        rms_dbfs = 10 * math.log10(mean_square)
        return CrestResult(peak_dbfs, rms_dbfs, max(0.0, peak_dbfs - rms_dbfs))


CREST = Crest()
