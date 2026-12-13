"""Transients: onset count, rate and strength (F4 REQ-6, goals.md Decisions 1 and 5). Version 0.1.0.

This docstring is the spec for any native port (ADR-005). There is no standard for transient
strength; the definition follows the PRD's example ("its first 10 ms are only about 4 dB above
its sustain") and is pinned by the drum-hit goldens.

- **Detector input:** `r[n] = mean over channels of |x[n]|`, the rectified mono sum (so mono and
  identical stereo read the same).
- **Envelopes:** two one-pole low-passes of `r`, run from zero state:
  `e[n] = (1 - a)·r[n] + a·e[n-1]` with `a = exp(-1 / (τ·rate))` and τ in seconds. The fast one
  has τ = `FAST_MS = 1` ms and the slow one τ = `SLOW_MS = 15` ms. Both are linear, so a gain
  scales both envelopes alike.
- **Candidates:** the samples where `fast > slow·10^(THRESHOLD_DB/20)` becomes true (false on
  the sample before, or the first sample), with `THRESHOLD_DB = 10`, and where the fast envelope
  then exceeds `10^(FLOOR_DBFS/20)` somewhere in the attack window, with `FLOOR_DBFS = -60`.
  Where the onset falls depends only on the envelopes' ratio, so a gain never moves it. A
  candidate within `HOLD_OFF_MS = 50` of the previous candidate that passed the floor is ignored,
  so one hit counts once.
- **Strength of a candidate at sample o:** `10·log10(E_attack / E_sustain)`, where `E_attack` is
  the mean square over all channels (pooled, Decision 1) of samples `[o, o + A)` and `E_sustain`
  that of `[o + A, o + A + S)`. A and S are `ATTACK_WINDOW_MS = 10` and
  `SUSTAIN_WINDOW_MS = 50` in samples, rounded. A strength above `MAX_STRENGTH_DB = 60`, or a
  silent sustain, reads `MAX_STRENGTH_DB`.
- **Onsets:** the candidates whose sustain window ends within the file and whose strength is at
  least `MIN_STRENGTH_DB = 2`. The second rule keeps a level step (noise or a tone that starts
  and stays) from counting, including one at the first sample, while a hit on the first sample
  still counts. A candidate dropped by either rule still starts a hold-off.
- **Results:** `count` is the number of onsets, `rate_per_second` is `count / duration` (0.0 for
  empty audio), and `strength_db` is the median strength over onsets, or None when there are none.

**Tuning (Phase 5).** The plan started from a 1 ms attack and 10 ms release fast follower, a 50 ms
slow one and a 6 dB threshold. An attack-release follower can't run as a linear filter (as a
Python loop it costs about a second per 30-second track), so both followers are plain one-poles.
With them, the 1/15 ms pair and 10 dB threshold leave about 1.5 dB of margin both ways: the
quietest hat of the `drum_pattern_noise` golden, 37 ms after a kick's tail, rises about 11.7 dB,
while stationary noise peaks at about 8.7 dB (mono pink noise, eight 30 s draws; white noise about
2.8 dB). A 50 ms slow follower still holds the kick's tail and misses that hat. Changing any
constant bumps the version.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.signal import lfilter  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from mixcompanion.audio import Audio

FAST_MS = 1.0
SLOW_MS = 15.0
THRESHOLD_DB = 10.0
FLOOR_DBFS = -60.0
HOLD_OFF_MS = 50.0
ATTACK_WINDOW_MS = 10.0
SUSTAIN_WINDOW_MS = 50.0
MIN_STRENGTH_DB = 2.0
MAX_STRENGTH_DB = 60.0


@dataclass(frozen=True)
class TransientsResult:
    count: int
    rate_per_second: float
    strength_db: float | None


def _frames(ms: float, sample_rate: int) -> int:
    return round(ms * sample_rate / 1000)


def _envelope(rectified: NDArray[np.float64], ms: float, sample_rate: int) -> NDArray[np.float64]:
    a = math.exp(-1000 / (ms * sample_rate))
    return np.asarray(lfilter([1 - a], [1, -a], rectified), dtype=np.float64)  # pyright: ignore[reportUnknownArgumentType]


def _candidates(rectified: NDArray[np.float64], sample_rate: int) -> list[int]:
    fast = _envelope(rectified, FAST_MS, sample_rate)
    slow = _envelope(rectified, SLOW_MS, sample_rate)
    above = fast > slow * 10 ** (THRESHOLD_DB / 20)
    rising = np.flatnonzero(above & ~np.concatenate(([False], above[:-1])))
    floor = 10 ** (FLOOR_DBFS / 20)
    attack = _frames(ATTACK_WINDOW_MS, sample_rate)
    hold_off = _frames(HOLD_OFF_MS, sample_rate)
    accepted: list[int] = []
    for index in rising.tolist():
        if accepted and index - accepted[-1] < hold_off:
            continue
        if float(np.max(fast[index : index + attack])) > floor:
            accepted.append(int(index))
    return accepted


def _strength(power: NDArray[np.float64], onset: int, attack: int, sustain: int) -> float:
    e_attack = float(np.mean(power[onset : onset + attack]))
    e_sustain = float(np.mean(power[onset + attack : onset + attack + sustain]))
    # e_attack > 0: the ratio can only rise past the threshold on a nonzero sample, since with
    # zero input the fast envelope decays faster than the slow one.
    if e_sustain == 0.0:
        return MAX_STRENGTH_DB
    return min(MAX_STRENGTH_DB, 10 * math.log10(e_attack / e_sustain))


@dataclass(frozen=True)
class Transients:
    name: str = "transients"
    version: str = "0.1.0"

    def measure(self, audio: Audio) -> TransientsResult:
        if audio.frames == 0:
            return TransientsResult(count=0, rate_per_second=0.0, strength_db=None)
        rate = audio.sample_rate
        samples = audio.samples
        power = np.mean(np.square(samples), axis=1)
        attack = _frames(ATTACK_WINDOW_MS, rate)
        sustain = _frames(SUSTAIN_WINDOW_MS, rate)
        strengths: list[float] = []
        for onset in _candidates(np.mean(np.abs(samples), axis=1), rate):
            if onset + attack + sustain > audio.frames:
                continue
            strength = _strength(power, onset, attack, sustain)
            if strength >= MIN_STRENGTH_DB:
                strengths.append(strength)
        count = len(strengths)
        return TransientsResult(
            count=count,
            rate_per_second=count / audio.duration_seconds,
            strength_db=float(np.median(strengths)) if strengths else None,
        )


TRANSIENTS = Transients()
