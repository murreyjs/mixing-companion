"""Transient strength orders hits by how far the attack stands above the sustain (F4 plan
Phase 5). These compare cases with each other, which the per-field harness can't express."""

from __future__ import annotations

import pytest

from mixcompanion.audio import read_audio
from mixcompanion.measures.transients import TRANSIENTS
from tests.golden.harness import AUDIO_DIR


def _strength(case: str) -> float:
    strength = TRANSIENTS.measure(read_audio(AUDIO_DIR / f"{case}.wav")).strength_db
    assert strength is not None, case
    return strength


@pytest.mark.parametrize(
    ("harder", "softer"),
    [("drum_hits_flat_11db", "drum_hits_flat_4db"), ("drum_hits_strong", "drum_hits_soft")],
)
def test_a_harder_attack_reads_higher(harder: str, softer: str) -> None:
    assert _strength(harder) > _strength(softer)
