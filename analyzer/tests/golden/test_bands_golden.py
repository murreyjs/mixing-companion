"""Band energies against golden values (F4 plan Phase 4, Decision 2).

A field is a band's ISO 266 label. `tones_63_1k_8k_m12dbfs` holds three sines at -12 dBFS peak,
each at a band's nominal center, so each of those bands reads -12 - 3.01 = -15.05 dB.
"""

from mixcompanion.measures.bands import BAND_ENERGIES
from tests.golden.harness import GoldenCase

MEASURE = "bands"


def test_bands_match_golden(golden: GoldenCase) -> None:
    result = BAND_ENERGIES.measure(golden.audio)
    golden.check(result.energy(golden.field))
