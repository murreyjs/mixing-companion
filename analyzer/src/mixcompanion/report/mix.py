"""The summed mix when the set has no master (F5 goals.md Decisions 1 and 8). Stub for TDD RED."""

from __future__ import annotations

from collections.abc import Sequence

from mixcompanion.audio import Audio


def sum_tracks(audios: Sequence[Audio], gains_db: Sequence[float]) -> Audio:
    raise NotImplementedError
