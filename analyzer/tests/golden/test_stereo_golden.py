"""Stereo correlation and width against analytic golden values (F4 plan Phase 6, Decision 6)."""

from mixcompanion.measures.stereo import STEREO
from tests.golden.harness import GoldenCase

MEASURE = "stereo"


def test_stereo_matches_golden(golden: GoldenCase) -> None:
    result = STEREO.measure(golden.audio)
    golden.check(getattr(result, golden.field))
