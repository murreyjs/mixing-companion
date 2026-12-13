"""Transients against analytic golden values (F4 plan Phase 5, Decision 5).

Count and rate are analytic for every drum case. Strength is analytic for the "flat" hits, whose
attack-to-sustain ratio is set exactly, and for the impulse, which has no sustain and so reads
the clamp. Steady signals (noise, a tone from the first sample) and silence have no transients.
"""

from mixcompanion.measures.transients import TRANSIENTS
from tests.golden.harness import GoldenCase

MEASURE = "transients"


def test_transients_match_golden(golden: GoldenCase) -> None:
    result = TRANSIENTS.measure(golden.audio)
    golden.check(getattr(result, golden.field))
