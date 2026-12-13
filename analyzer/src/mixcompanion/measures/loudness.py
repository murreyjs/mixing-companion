"""Loudness per ITU-R BS.1770-4 (F4 REQ-3, goals.md Decisions 1 and 3). Version 0.1.0.

This docstring is the spec for any native port (ADR-005).

- **K-weighting:** two biquads in series, a high shelf then the RLB high-pass, run on each
  channel from zero state. At 48 kHz they are BS.1770-4 Tables 1 and 2 (`BS1770_48K_SOS`). At
  other rates they come from the analog prototype through the bilinear transform, with
  libebur128's constants (`bilinear_k_weighting_sos`).
- **Blocks:** the hop is `round(0.1 · rate)` samples. The K-weighted signal is cut into whole
  hops (a trailing partial hop is dropped). A momentary block is 4 hops (400 ms) and a short-term
  window is 30 hops (3 s), each starting on every hop and only where it fits in full. A block's
  power `z` is the sum over channels (weight 1.0) of each channel's mean square, and its loudness
  is `-0.691 + 10·log10(z)`.
- **Series:** `momentary_lufs` and `short_term_lufs` hold every block's loudness in time order,
  including values below the gates. A block whose power is exactly 0 gives None, never -inf.
- **Integrated:** blocks above the absolute gate (loudness > -70 LUFS) are kept. The relative gate
  is the loudness of their mean power minus 10 LU, and blocks above both gates are kept.
  Integrated loudness is the loudness of the mean power of the kept blocks. It is None when no
  block passes the absolute gate, including files shorter than 400 ms and silence.
- **Short-term maximum:** the highest short-term value, or None when there is none (files
  shorter than 3 s, silence) or it is not above -70 LUFS.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray
from scipy.signal import sosfilt  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from mixcompanion.audio import Audio

HOP_SECONDS = 0.1
MOMENTARY_HOPS = 4
SHORT_TERM_HOPS = 30
OFFSET_DB = -0.691
ABSOLUTE_GATE_LUFS = -70.0
RELATIVE_GATE_LU = -10.0

BS1770_48K_SOS: NDArray[np.float64] = np.array(
    [
        [
            1.53512485958697,
            -2.69169618940638,
            1.19839281085285,
            1.0,
            -1.69065929318241,
            0.73248077421585,
        ],
        [1.0, -2.0, 1.0, 1.0, -1.99004745483398, 0.99007225036621],
    ]
)
"""BS.1770-4 Table 1 (high shelf) and Table 2 (RLB high-pass) as second-order sections, each row
`[b0, b1, b2, a0, a1, a2]`."""


def bilinear_k_weighting_sos(sample_rate: int) -> NDArray[np.float64]:
    """K-weighting for any rate, from the analog prototype through the bilinear transform."""
    # High shelf.
    k = math.tan(math.pi * 1681.974450955533 / sample_rate)
    q = 0.7071752369554196
    vh = 10 ** (3.999843853973347 / 20)
    vb = vh**0.4996667741545416
    a0 = 1 + k / q + k * k
    shelf = [
        (vh + vb * k / q + k * k) / a0,
        2 * (k * k - vh) / a0,
        (vh - vb * k / q + k * k) / a0,
        1.0,
        2 * (k * k - 1) / a0,
        (1 - k / q + k * k) / a0,
    ]
    # RLB high-pass.
    k = math.tan(math.pi * 38.13547087602444 / sample_rate)
    q = 0.5003270373238773
    a0 = 1 + k / q + k * k
    highpass = [1.0, -2.0, 1.0, 1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    return np.array([shelf, highpass])


def k_weighting_sos(sample_rate: int) -> NDArray[np.float64]:
    """The K-weighting filter for `sample_rate`: the BS.1770-4 table at 48 kHz, else derived."""
    if sample_rate == 48_000:
        return BS1770_48K_SOS.copy()
    return bilinear_k_weighting_sos(sample_rate)


@dataclass(frozen=True)
class LoudnessResult:
    integrated_lufs: float | None
    short_term_lufs_max: float | None
    momentary_lufs: tuple[float | None, ...]
    short_term_lufs: tuple[float | None, ...]


def _lufs(power: float) -> float | None:
    return OFFSET_DB + 10 * math.log10(power) if power > 0.0 else None


def _window_powers(hop_energy: NDArray[np.float64], hops: int, hop: int) -> NDArray[np.float64]:
    """The power of every window of `hops` whole hops, one per hop."""
    if len(hop_energy) < hops:
        return np.zeros(0)
    return np.sum(sliding_window_view(hop_energy, hops), axis=1) / (hops * hop)


def _integrated(block_powers: NDArray[np.float64]) -> float | None:
    loudness = np.array([_lufs(float(z)) or -math.inf for z in block_powers])
    above_absolute = block_powers[loudness > ABSOLUTE_GATE_LUFS]
    if above_absolute.size == 0:
        return None
    relative_gate = OFFSET_DB + 10 * math.log10(float(np.mean(above_absolute))) + RELATIVE_GATE_LU
    kept = block_powers[(loudness > ABSOLUTE_GATE_LUFS) & (loudness > relative_gate)]
    return _lufs(float(np.mean(kept)))


@dataclass(frozen=True)
class Loudness:
    name: str = "loudness"
    version: str = "0.1.0"

    def measure(self, audio: Audio) -> LoudnessResult:
        hop = round(audio.sample_rate * HOP_SECONDS)
        frames, channels = audio.samples.shape
        hops = frames // hop
        if hops < MOMENTARY_HOPS:
            return LoudnessResult(None, None, (), ())

        weighted = np.asarray(
            sosfilt(  # pyright: ignore[reportUnknownArgumentType]
                k_weighting_sos(audio.sample_rate), audio.samples[: hops * hop], axis=0
            ),
            dtype=np.float64,
        )
        hop_energy = np.sum(np.square(weighted).reshape(hops, hop, channels), axis=(1, 2))
        momentary = _window_powers(hop_energy, MOMENTARY_HOPS, hop)
        short_term = _window_powers(hop_energy, SHORT_TERM_HOPS, hop)

        short_term_lufs = tuple(_lufs(float(z)) for z in short_term)
        values = [v for v in short_term_lufs if v is not None]
        short_term_max = max(values) if values else None
        if short_term_max is not None and short_term_max <= ABSOLUTE_GATE_LUFS:
            short_term_max = None
        return LoudnessResult(
            integrated_lufs=_integrated(momentary),
            short_term_lufs_max=short_term_max,
            momentary_lufs=tuple(_lufs(float(z)) for z in momentary),
            short_term_lufs=short_term_lufs,
        )


LOUDNESS = Loudness()
