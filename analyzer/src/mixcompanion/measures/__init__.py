"""Per-track measurements and their registry (F4).

`REGISTRY` lists the measurements in report order. Each phase of F4 adds one. Every one is a
placeholder until the listening experiment validates it (CLAUDE.md), so `measure_versions`
marks them all `placeholder`.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    MeasureVersion,
    Status,
)
from mixcompanion.measures.bands import BAND_ENERGIES
from mixcompanion.measures.base import Measurement
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import LOUDNESS
from mixcompanion.measures.stereo import STEREO
from mixcompanion.measures.transients import TRANSIENTS

REGISTRY: tuple[Measurement[Any], ...] = (CREST, LOUDNESS, BAND_ENERGIES, TRANSIENTS, STEREO)


def measure_versions(
    measurements: Iterable[Measurement[Any]] = REGISTRY,
) -> dict[str, MeasureVersion]:
    """The `meta.measure_versions` map, in registry order."""
    return {
        m.name: MeasureVersion(version=m.version, status=Status.placeholder) for m in measurements
    }
