"""Integrated loudness against pyloudnorm, an independent BS.1770-4 implementation (F4 plan
Phase 3, Decision 3). pyloudnorm is a dev dependency only.

The signals are stereo noise and sine mixtures, some with level steps that the gates act on
(including steps below the absolute gate), at 44.1, 48 and 96 kHz.
"""

from __future__ import annotations

import numpy as np
import pyloudnorm  # pyright: ignore[reportMissingTypeStubs]
import pytest
from numpy.typing import NDArray

from mixcompanion.audio import Audio
from mixcompanion.measures.loudness import LOUDNESS

RATES = (44_100, 48_000, 96_000)
SEEDS = range(6)
TOLERANCE = 0.05
STEP_LEVELS_DB = (0.0, -6.0, -15.0, -30.0, -80.0)


def mixture(seed: int, rate: int) -> NDArray[np.float64]:
    """4 to 6 s of stereo noise and sine. Odd seeds step the level every 0.5 s."""
    rng = np.random.Generator(np.random.PCG64(seed))
    frames = int(rng.uniform(4.0, 6.0) * rate)
    t = np.arange(frames) / rate
    sine = np.sin(2 * np.pi * rng.uniform(30.0, min(15_000.0, rate / 2.5)) * t)
    noise_share = rng.uniform(0.0, 1.0)
    left = (1 - noise_share) * sine + noise_share * rng.standard_normal(frames)
    right = (1 - noise_share) * sine + noise_share * rng.standard_normal(frames)
    samples = np.stack([left, right], axis=1)
    if seed % 2:
        chunk = rate // 2
        steps = rng.choice(STEP_LEVELS_DB, size=frames // chunk + 1)
        gains = np.repeat(10 ** (steps / 20), chunk)[:frames]
        samples *= gains[:, np.newaxis]
    peak = float(np.max(np.abs(samples)))
    return samples * (10 ** (rng.uniform(-30.0, -3.0) / 20) / peak)


@pytest.mark.parametrize("rate", RATES)
@pytest.mark.parametrize("seed", SEEDS)
def test_integrated_loudness_matches_pyloudnorm(seed: int, rate: int) -> None:
    samples = mixture(seed, rate)
    meter = pyloudnorm.Meter(rate)  # pyright: ignore[reportUnknownMemberType]
    want = float(meter.integrated_loudness(samples))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    got = LOUDNESS.measure(Audio(samples=samples, sample_rate=rate)).integrated_lufs
    assert got is not None
    assert abs(got - want) <= TOLERANCE, f"ours {got:.4f}, pyloudnorm {want:.4f}"
