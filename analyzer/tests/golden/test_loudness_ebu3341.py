"""The EBU Tech 3341 loudness cases that are plain 1 kHz stereo sines (F4 plan Phase 3).

The signals are built here from the published description, never stored (goals.md Decision 10).
Levels are sine peaks in dBFS, the same in both channels, so each reads its level in LUFS. Every
expected value also follows from the gating maths, which the comments spell out.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from mixcompanion.audio import Audio
from mixcompanion.measures.loudness import LOUDNESS

RATE = 48_000
TOLERANCE = 0.1


def stereo_sine(segments: list[tuple[float, float]], *, freq: float = 1000.0) -> Audio:
    """A continuous-phase stereo sine whose peak steps through (seconds, dBFS) segments."""
    gains = np.concatenate(
        [np.full(round(seconds * RATE), 10 ** (db / 20)) for seconds, db in segments]
    )
    t = np.arange(len(gains)) / RATE
    signal = gains * np.sin(2 * np.pi * freq * t)
    return Audio(samples=np.stack([signal, signal], axis=1), sample_rate=RATE)


def _close(actual: float | None, want: float) -> bool:
    return actual is not None and math.isclose(actual, want, abs_tol=TOLERANCE)


@pytest.mark.parametrize(("case", "level"), [("1", -23.0), ("2", -33.0)])
def test_constant_level_reads_its_level_everywhere(case: str, level: float) -> None:
    result = LOUDNESS.measure(stereo_sine([(20.0, level)]))
    assert _close(result.integrated_lufs, level), (case, result.integrated_lufs)
    assert _close(result.short_term_lufs_max, level), (case, result.short_term_lufs_max)
    assert all(_close(m, level) for m in result.momentary_lufs), case
    assert all(_close(s, level) for s in result.short_term_lufs), case


@pytest.mark.parametrize(
    ("case", "segments"),
    [
        # The -36 parts are 13 LU below the -23 part, so the relative gate (-10 LU below the
        # absolute-gated mean, about -33) drops them.
        ("3", [(10.0, -36.0), (60.0, -23.0), (10.0, -36.0)]),
        # The -72 parts also fall below the absolute gate (-70 LUFS).
        ("4", [(10.0, -72.0), (10.0, -36.0), (60.0, -23.0), (10.0, -36.0), (10.0, -72.0)]),
        # Nothing is gated: the power mean of 20 s at -26, 20.1 s at -20 and 20 s at -26 is -23.
        ("5", [(20.0, -26.0), (20.1, -20.0), (20.0, -26.0)]),
    ],
)
def test_gated_level_steps_read_minus_23(case: str, segments: list[tuple[float, float]]) -> None:
    result = LOUDNESS.measure(stereo_sine(segments))
    assert _close(result.integrated_lufs, -23.0), (case, result.integrated_lufs)


def test_short_term_window_over_alternating_levels_reads_minus_23() -> None:
    # Case 9: 1.34 s at -20 then 1.66 s at -30, repeated. Every 3 s window holds one of each:
    # 10·log10((1.34·0.01 + 1.66·0.001) / 3) = -22.99.
    result = LOUDNESS.measure(stereo_sine([(1.34, -20.0), (1.66, -30.0)] * 20))
    assert result.short_term_lufs
    assert all(_close(s, -23.0) for s in result.short_term_lufs)


def test_momentary_window_over_alternating_levels_reads_minus_23() -> None:
    # Case 12: 0.18 s at -20 then 0.22 s at -30, repeated. Every 400 ms block holds one of each:
    # 10·log10((0.18·0.01 + 0.22·0.001) / 0.4) = -22.97.
    result = LOUDNESS.measure(stereo_sine([(0.18, -20.0), (0.22, -30.0)] * 25))
    assert result.momentary_lufs
    assert all(_close(m, -23.0) for m in result.momentary_lufs)


def test_derived_coefficients_at_44k1_read_minus_23() -> None:
    # A 997 Hz sine (coprime with 44.1 kHz, so every sample value differs) at 44.1 kHz checks the
    # coefficients derived through the bilinear transform.
    rate = 44_100
    t = np.arange(10 * rate) / rate
    signal = 10 ** (-23 / 20) * np.sin(2 * np.pi * 997.0 * t)
    audio = Audio(samples=np.stack([signal, signal], axis=1), sample_rate=rate)
    result = LOUDNESS.measure(audio)
    assert _close(result.integrated_lufs, -23.0), result.integrated_lufs
    assert _close(result.short_term_lufs_max, -23.0), result.short_term_lufs_max
