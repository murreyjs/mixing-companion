"""The transients measurement: identity, registration, constants and edge cases (F4 plan
Phase 5, Decision 5)."""

from __future__ import annotations

import numpy as np
import pytest

import mixcompanion.measures.transients as transients_module
from mixcompanion.audio import Audio
from mixcompanion.measures import REGISTRY, measure_versions
from mixcompanion.measures.bands import BAND_ENERGIES
from mixcompanion.measures.transients import (
    HOLD_OFF_MS,
    MAX_STRENGTH_DB,
    TRANSIENTS,
    TransientsResult,
)

RATE = 48_000
CONSTANTS = (
    "FAST_ATTACK_MS",
    "FAST_RELEASE_MS",
    "SLOW_MS",
    "THRESHOLD_DB",
    "FLOOR_DBFS",
    "HOLD_OFF_MS",
    "ATTACK_WINDOW_MS",
    "SUSTAIN_WINDOW_MS",
    "MIN_STRENGTH_DB",
    "MAX_STRENGTH_DB",
)


def _frames(ms: float) -> int:
    return round(ms * RATE / 1000)


def _flat_hit(ratio_db: float, tone_hz: float = 1000.0) -> np.ndarray:
    """10 ms at -6 dBFS peak, then 100 ms at `ratio_db` below it, no ramps."""
    envelope = np.concatenate([np.ones(_frames(10)), np.full(_frames(100), 10 ** (-ratio_db / 20))])
    return 0.5 * envelope * np.sin(2 * np.pi * tone_hz * np.arange(len(envelope)) / RATE)


def _audio(seconds: float, *hits: tuple[float, np.ndarray]) -> Audio:
    signal = np.zeros(_frames(seconds * 1000))
    for at_seconds, burst in hits:
        start = _frames(at_seconds * 1000)
        end = min(start + len(burst), len(signal))
        signal[start:end] = burst[: end - start]
    return Audio(samples=signal[:, np.newaxis], sample_rate=RATE)


def test_transients_is_named_versioned_and_registered_after_bands() -> None:
    assert TRANSIENTS.name == "transients"
    assert TRANSIENTS.version == "0.1.0"
    assert REGISTRY.index(TRANSIENTS) == REGISTRY.index(BAND_ENERGIES) + 1
    assert "transients" in measure_versions()


@pytest.mark.parametrize("name", CONSTANTS)
def test_every_constant_is_recorded_in_the_docstring(name: str) -> None:
    value = getattr(transients_module, name)
    assert f"`{name} = {value:g}`" in (transients_module.__doc__ or "")


def test_result_types_are_plain() -> None:
    result = TRANSIENTS.measure(_audio(1.0, (0.2, _flat_hit(10.0))))
    assert isinstance(result, TransientsResult)
    assert type(result.count) is int
    assert type(result.rate_per_second) is float
    assert type(result.strength_db) is float


def test_empty_audio_has_no_transients() -> None:
    result = TRANSIENTS.measure(Audio(samples=np.zeros((0, 2)), sample_rate=RATE))
    assert result == TransientsResult(count=0, rate_per_second=0.0, strength_db=None)


def test_rate_is_count_over_duration() -> None:
    hit = _flat_hit(10.0)
    result = TRANSIENTS.measure(_audio(2.5, (0.2, hit), (1.2, hit)))
    assert result.count == 2
    assert result.rate_per_second == 2 / 2.5


def test_a_flat_hit_reads_its_set_ratio() -> None:
    result = TRANSIENTS.measure(_audio(1.0, (0.2, _flat_hit(8.0))))
    assert result.strength_db is not None and abs(result.strength_db - 8.0) < 0.5


def test_strength_is_the_median_over_onsets() -> None:
    result = TRANSIENTS.measure(
        _audio(2.0, (0.2, _flat_hit(5.0)), (0.7, _flat_hit(9.0)), (1.2, _flat_hit(15.0)))
    )
    assert result.count == 3
    assert result.strength_db is not None and abs(result.strength_db - 9.0) < 0.5


def test_mono_and_dual_mono_read_the_same() -> None:
    mono = _audio(1.0, (0.2, _flat_hit(10.0)))
    dual = Audio(samples=np.repeat(mono.samples, 2, axis=1), sample_rate=RATE)
    assert TRANSIENTS.measure(dual) == TRANSIENTS.measure(mono)


def test_hits_inside_the_hold_off_count_once() -> None:
    hit = _flat_hit(20.0)
    close = HOLD_OFF_MS / 2 / 1000
    assert TRANSIENTS.measure(_audio(1.0, (0.2, hit), (0.2 + close, hit))).count == 1


def test_hits_just_past_the_hold_off_count_twice() -> None:
    hit = _flat_hit(20.0)
    apart = (HOLD_OFF_MS + 30) / 1000
    assert TRANSIENTS.measure(_audio(1.0, (0.2, hit), (0.2 + apart, hit))).count == 2


def test_an_onset_too_near_the_end_is_not_counted() -> None:
    # The sustain window would run past the end of the file.
    assert TRANSIENTS.measure(_audio(0.23, (0.2, _flat_hit(10.0)))).count == 0


def test_a_steady_tone_entering_mid_file_is_not_a_transient() -> None:
    tone = 0.5 * np.sin(2 * np.pi * 1000.0 * np.arange(_frames(500)) / RATE)
    result = TRANSIENTS.measure(_audio(1.0, (0.3, tone)))
    assert (result.count, result.strength_db) == (0, None)


def test_a_hit_with_no_sustain_reads_the_clamp() -> None:
    click = np.zeros(_frames(1))
    click[0] = 0.5
    result = TRANSIENTS.measure(_audio(1.0, (0.5, click)))
    assert (result.count, result.strength_db) == (1, MAX_STRENGTH_DB)


def test_a_hit_below_the_floor_is_not_counted() -> None:
    quiet = _flat_hit(10.0) * 10 ** (-70 / 20)  # peak about -76 dBFS
    assert TRANSIENTS.measure(_audio(1.0, (0.2, quiet))).count == 0
