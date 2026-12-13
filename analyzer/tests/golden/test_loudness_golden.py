"""Loudness against analytic golden values (F4 plan Phase 3, Decision 3).

A 1 kHz sine at a peak of A dBFS in both channels reads A LUFS: the K-weighting gain at 1 kHz is
about +0.69 dB, which cancels BS.1770's -0.691 offset. The same sine in one channel reads 3.01 dB
lower, since channels sum with weight 1.0.
"""

from mixcompanion.measures.loudness import LOUDNESS
from tests.golden.harness import GoldenCase

MEASURE = "loudness"


def test_loudness_matches_golden(golden: GoldenCase) -> None:
    result = LOUDNESS.measure(golden.audio)
    golden.check(getattr(result, golden.field))
