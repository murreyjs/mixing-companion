"""Shared hypothesis strategies and helpers for the measurement property tests (F4).

Signals are short stereo mixtures of noise and a sine, with peaks of at most 0.5 (-6 dBFS), so
any gain from `gains_db` (at most +6 dB) keeps them within full scale. Hypothesis draws the
parameters and a seed; numpy makes the samples, which keeps generation fast.
"""

from __future__ import annotations

import numpy as np
from hypothesis import strategies as st

from mixcompanion.audio import Audio

SAMPLE_RATE = 48_000
MIN_SECONDS = 0.5
MAX_SECONDS = 2.0
MAX_PEAK = 0.5
MAX_GAIN_DB = 20 * np.log10(1 / MAX_PEAK)  # +6.02 dB


@st.composite
def stereo_signals(
    draw: st.DrawFn, min_seconds: float = MIN_SECONDS, max_seconds: float = MAX_SECONDS
) -> Audio:
    """A stereo noise and sine mixture with a peak between -40 and -6 dBFS, lasting between
    `min_seconds` and `max_seconds`."""
    seed = draw(st.integers(min_value=0, max_value=2**32 - 1))
    seconds = draw(st.floats(min_value=min_seconds, max_value=max_seconds))
    peak_db = draw(st.floats(min_value=-40.0, max_value=-6.03))
    noise_share = draw(st.floats(min_value=0.0, max_value=1.0))
    side_share = draw(st.floats(min_value=0.0, max_value=1.0))
    freq = draw(st.floats(min_value=30.0, max_value=15_000.0))

    rng = np.random.Generator(np.random.PCG64(seed))
    frames = int(seconds * SAMPLE_RATE)
    t = np.arange(frames) / SAMPLE_RATE
    sine = np.sin(2 * np.pi * freq * t + rng.uniform(0, 2 * np.pi))
    mid = rng.standard_normal(frames)
    side = rng.standard_normal(frames)
    left = (1 - noise_share) * sine + noise_share * mid
    right = (1 - noise_share) * sine + noise_share * ((1 - side_share) * mid + side_share * side)
    samples = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(samples)))
    if peak == 0.0:  # a zero-length or all-zero mix can't be scaled; use the sine alone
        samples = np.stack([sine, sine], axis=1)
        peak = float(np.max(np.abs(samples)))
    samples *= 10 ** (peak_db / 20) / peak
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def gains_db() -> st.SearchStrategy[float]:
    """Gains that keep every `stereo_signals` sample within full scale."""
    return st.floats(min_value=-24.0, max_value=MAX_GAIN_DB)


def apply_gain(audio: Audio, gain_db: float) -> Audio:
    return Audio(
        samples=audio.samples * 10 ** (gain_db / 20),
        sample_rate=audio.sample_rate,
        path=audio.path,
    )


def assert_db_shift(
    before: float | None, after: float | None, gain_db: float, tolerance: float = 0.01
) -> None:
    """`after` is `before` moved by `gain_db`, or both are None (nothing to measure)."""
    if before is None or after is None:
        assert before is None and after is None, f"before={before}, after={after}"
        return
    shift = after - before
    assert abs(shift - gain_db) <= tolerance, (
        f"expected a {gain_db:+.3f} dB shift, got {shift:+.3f} dB ({before} -> {after})"
    )
