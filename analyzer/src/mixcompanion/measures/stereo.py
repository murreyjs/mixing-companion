"""Stereo correlation and width (F4 REQ-7, goals.md Decision 6). Version 0.1.0.

This docstring is the spec for any native port (ADR-005). Both values cover the whole file.

- `correlation = Σ L·R / √(Σ L² · Σ R²)`, with no mean removal (the phase-meter definition),
  clamped to [-1, 1] to remove rounding error. Identical channels give 1, inverted R gives -1,
  and independent or quadrature signals give about 0. It ignores a level difference between the
  channels.
- `width = Σ S² / (Σ M² + Σ S²)`, with `M = (L+R)/2` and `S = (L-R)/2`, clamped to [0, 1]: the
  side energy as a share of the total. Identical channels give 0, inverted R gives 1, and
  equal-level independent signals give 0.5. Flipping one channel's polarity swaps M and S, so it
  maps `width` to `1 - width`.

Both are None for a mono file, an empty signal and digital silence (Σ L² + Σ R² is exactly 0).
If only one channel is silent, correlation is None (it is 0/0) and width is 0.5.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from mixcompanion.audio import Audio


@dataclass(frozen=True)
class StereoResult:
    correlation: float | None
    width: float | None


@dataclass(frozen=True)
class Stereo:
    name: str = "stereo"
    version: str = "0.1.0"

    def measure(self, audio: Audio) -> StereoResult:
        if audio.channels != 2:
            return StereoResult(None, None)
        left = audio.samples[:, 0]
        right = audio.samples[:, 1]
        left_energy = float(np.dot(left, left))
        right_energy = float(np.dot(right, right))
        if left_energy + right_energy == 0.0:
            return StereoResult(None, None)
        mid = (left + right) / 2
        side = (left - right) / 2
        mid_energy = float(np.dot(mid, mid))
        side_energy = float(np.dot(side, side))
        width = min(1.0, max(0.0, side_energy / (mid_energy + side_energy)))
        if left_energy == 0.0 or right_energy == 0.0:
            return StereoResult(None, width)
        cross = float(np.dot(left, right))
        correlation = min(1.0, max(-1.0, cross / math.sqrt(left_energy * right_energy)))
        return StereoResult(correlation, width)


STEREO = Stereo()
