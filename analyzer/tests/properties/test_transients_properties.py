"""Invariants of transient detection (F4 plan Phase 5, goals.md Testing Requirements).

Signals are trains of tone bursts with a set attack-to-sustain ratio over low noise, stereo with
a random balance. Gains keep every burst at least 20 dB above the detector's absolute floor, so
only the relative envelope decides what counts.
"""

from __future__ import annotations

import math

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from mixcompanion.audio import Audio
from mixcompanion.measures.transients import TRANSIENTS, TransientsResult
from tests.properties.strategies import SAMPLE_RATE, apply_gain, gains_db, stereo_signals

MIN_PEAK_DB = -30.0
MAX_PEAK_DB = -6.03
MIN_GAIN_DB = -10.0  # keeps the quietest peak at -40 dBFS
STRENGTH_TOLERANCE_DB = 0.05


def _hit_train(
    seed: int,
    *,
    tone_hz: float,
    ratio_db: float,
    period_s: float,
    hits: int,
    noise_db: float,
    balance: float,
    peak_db: float,
) -> Audio:
    rng = np.random.Generator(np.random.PCG64(seed))

    def ms(value: float) -> int:
        return round(value * SAMPLE_RATE / 1000)

    sustain = 10 ** (-ratio_db / 20)
    envelope = np.concatenate(
        [
            np.linspace(0.0, 1.0, ms(0.5), endpoint=False),
            np.ones(ms(10)),
            np.full(ms(60), sustain),
            np.linspace(sustain, 0.0, ms(10)),
        ]
    )
    burst = envelope * np.sin(2 * np.pi * tone_hz * np.arange(len(envelope)) / SAMPLE_RATE)
    period = round(period_s * SAMPLE_RATE)
    frames = period * hits + ms(100)
    mono = np.zeros(frames)
    for i in range(hits):
        mono[i * period : i * period + len(burst)] += burst
    noise = 10 ** (noise_db / 20) * rng.standard_normal((frames, 2))
    samples = np.stack([mono, balance * mono], axis=1) + noise
    samples *= 10 ** (peak_db / 20) / float(np.max(np.abs(samples)))
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


@st.composite
def hit_train_params(draw: st.DrawFn) -> dict[str, float | int]:
    return {
        "seed": draw(st.integers(min_value=0, max_value=2**32 - 1)),
        "tone_hz": draw(st.floats(min_value=100.0, max_value=6000.0)),
        "ratio_db": draw(st.floats(min_value=3.0, max_value=20.0)),
        "period_s": draw(st.floats(min_value=0.15, max_value=0.5)),
        "hits": draw(st.integers(min_value=1, max_value=6)),
        "noise_db": draw(st.floats(min_value=-70.0, max_value=-40.0)),
        "balance": draw(st.floats(min_value=0.0, max_value=1.0)),
        "peak_db": draw(st.floats(min_value=MIN_PEAK_DB, max_value=MAX_PEAK_DB)),
    }


def _train(params: dict[str, float | int]) -> Audio:
    return _hit_train(
        int(params["seed"]),
        tone_hz=float(params["tone_hz"]),
        ratio_db=float(params["ratio_db"]),
        period_s=float(params["period_s"]),
        hits=int(params["hits"]),
        noise_db=float(params["noise_db"]),
        balance=float(params["balance"]),
        peak_db=float(params["peak_db"]),
    )


def _assert_same(before: TransientsResult, after: TransientsResult) -> None:
    assert after.count == before.count
    assert after.rate_per_second == before.rate_per_second
    if before.strength_db is None or after.strength_db is None:
        assert before.strength_db is None and after.strength_db is None
        return
    assert abs(after.strength_db - before.strength_db) <= STRENGTH_TOLERANCE_DB, (before, after)


@settings(max_examples=50, deadline=None)
@given(params=hit_train_params(), gain_db=st.floats(min_value=MIN_GAIN_DB, max_value=6.0))
def test_gain_leaves_count_and_strength_unchanged(
    params: dict[str, float | int], gain_db: float
) -> None:
    audio = _train(params)
    _assert_same(TRANSIENTS.measure(audio), TRANSIENTS.measure(apply_gain(audio, gain_db)))


@settings(max_examples=50, deadline=None)
@given(params=hit_train_params())
def test_every_hit_counts_once(params: dict[str, float | int]) -> None:
    result = TRANSIENTS.measure(_train(params))
    assert result.count == params["hits"]
    assert result.strength_db is not None


@settings(max_examples=50, deadline=None)
@given(audio=stereo_signals(), gain_db=gains_db())
def test_gain_leaves_steady_signals_unchanged(audio: Audio, gain_db: float) -> None:
    _assert_same(TRANSIENTS.measure(audio), TRANSIENTS.measure(apply_gain(audio, gain_db)))


@settings(max_examples=50, deadline=None)
@given(params=hit_train_params())
def test_channel_swap_changes_nothing(params: dict[str, float | int]) -> None:
    audio = _train(params)
    swapped = Audio(samples=audio.samples[:, ::-1].copy(), sample_rate=audio.sample_rate)
    assert TRANSIENTS.measure(swapped) == TRANSIENTS.measure(audio)


@settings(max_examples=50, deadline=None)
@given(params=hit_train_params(), softer_by_db=st.floats(min_value=0.5, max_value=10.0))
def test_a_softer_attack_never_reads_higher(
    params: dict[str, float | int], softer_by_db: float
) -> None:
    harder = TRANSIENTS.measure(_train(params))
    softer_params = {**params, "ratio_db": max(3.0, float(params["ratio_db"]) - softer_by_db)}
    softer = TRANSIENTS.measure(_train(softer_params))
    assert harder.strength_db is not None and softer.strength_db is not None
    assert softer.strength_db <= harder.strength_db + STRENGTH_TOLERANCE_DB


@settings(max_examples=50, deadline=None)
@given(
    frames=st.integers(min_value=0, max_value=64),
    channels=st.integers(min_value=1, max_value=2),
)
def test_digital_silence_of_any_length_has_no_transients(frames: int, channels: int) -> None:
    result = TRANSIENTS.measure(
        Audio(samples=np.zeros((frames, channels)), sample_rate=SAMPLE_RATE)
    )
    assert (result.count, result.rate_per_second, result.strength_db) == (0, 0.0, None)


@settings(max_examples=50, deadline=None)
@given(
    samples=st.lists(
        st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, width=32),
        min_size=1,
        max_size=64,
    )
)
def test_very_short_signals_have_no_transients(samples: list[float]) -> None:
    # Shorter than the attack and sustain windows, so no onset can be measured.
    result = TRANSIENTS.measure(
        Audio(samples=np.array(samples, dtype=np.float64)[:, np.newaxis], sample_rate=SAMPLE_RATE)
    )
    assert (result.count, result.rate_per_second, result.strength_db) == (0, 0.0, None)
    assert math.isfinite(result.rate_per_second)
