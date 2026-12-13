"""Crest factor and level against analytic golden values (F4 plan Phase 2, Decision 4)."""

from mixcompanion.measures.crest import CREST
from tests.golden.harness import GoldenCase

MEASURE = "crest"


def test_crest_matches_golden(golden: GoldenCase) -> None:
    result = CREST.measure(golden.audio)
    golden.check(getattr(result, golden.field))
