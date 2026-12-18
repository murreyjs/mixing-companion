"""The reference relation: a reference file's levels, the loudness-match gain and the tonal delta
per octave region (F5 REQ-5, goals.md Decisions 9 and 10). Version 0.1.0, placeholder.

This docstring is the spec for any native port (ADR-005).

- **Input (Decision 9):** a file path. The reference is read at its own rate and length and
  measured with the F4 measurements (loudness, crest, stereo, bands); it isn't resampled.
- **Levels:** integrated loudness, crest, width and the ten region energies (`measures.regions`,
  whole file, NaN where silent or where no band has a filter below the file's Nyquist).
- **Loudness-match gain (Decision 10):** mix integrated loudness minus reference integrated
  loudness, the gain that brings the reference to the mix's loudness. None when either
  loudness is None, and then there's no delta and no reference comparison at all.
- **Region delta:** mix region energy minus (reference region energy plus the gain), so a
  reference that differs only in level has every delta 0. A region that is NaN on either side
  (silent, or above either file's Nyquist) has no delta.
- Level comparisons (loudness, crest, width) use the raw values, not the gain; they are the
  rules' job (`report.rules`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from mixcompanion.audio import Audio, read_audio
from mixcompanion.contracts.generated.mcp.v0.set_reference_output_schema import SetReferenceOutput
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import BandEnergy
from mixcompanion.measures.bands import BandEnergiesResult, band_blocks, energies_from_blocks
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import LOUDNESS
from mixcompanion.measures.regions import region_energies_db
from mixcompanion.measures.stereo import STEREO

REFERENCE_VERSION = "0.1.0"


@dataclass(frozen=True, eq=False)
class Levels:
    """The values a mix and its reference are compared on. `region_db` has shape (regions,),
    NaN where a region has no energy."""

    integrated_lufs: float | None
    crest_db: float | None
    width: float | None
    region_db: NDArray[np.float64]


@dataclass(frozen=True, eq=False)
class ReferenceSummary:
    """A measured reference file: its levels and band energies at its own rate."""

    path: Path
    sample_rate: int
    levels: Levels
    bands: BandEnergiesResult


@dataclass(frozen=True)
class ReferenceDelta:
    """The loudness-match gain and the delta per region (None where a side is silent)."""

    loudness_match_gain_db: float
    region_deltas_db: tuple[float | None, ...]


def _levels(audio: Audio) -> tuple[Levels, BandEnergiesResult]:
    blocks = band_blocks(audio)
    levels = Levels(
        integrated_lufs=LOUDNESS.measure(audio).integrated_lufs,
        crest_db=CREST.measure(audio).crest_db,
        width=STEREO.measure(audio).width,
        region_db=region_energies_db(blocks.whole_file),
    )
    return levels, energies_from_blocks(blocks, audio.sample_rate)


def measure_levels(audio: Audio) -> Levels:
    return _levels(audio)[0]


def measure_reference(path: Path | str) -> ReferenceSummary:
    """Reads and measures a reference file. Raises AudioError when it can't be read."""
    return measure_reference_audio(read_audio(path), path)


def measure_reference_audio(audio: Audio, path: Path | str) -> ReferenceSummary:
    """Measures reference audio already read, such as a section of the file at `path`."""
    levels, bands = _levels(audio)
    return ReferenceSummary(
        path=Path(path), sample_rate=audio.sample_rate, levels=levels, bands=bands
    )


def reference_delta(mix: Levels, reference: Levels) -> ReferenceDelta | None:
    """The gain and region deltas of `mix` against `reference`; None without both loudnesses."""
    if mix.integrated_lufs is None or reference.integrated_lufs is None:
        return None
    gain = mix.integrated_lufs - reference.integrated_lufs
    deltas = mix.region_db - (reference.region_db + gain)
    return ReferenceDelta(
        loudness_match_gain_db=gain,
        region_deltas_db=tuple(None if math.isnan(d) else d for d in deltas.tolist()),
    )


def _db(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def set_reference_output(
    reference: ReferenceSummary, loudness_match_gain_db: float
) -> SetReferenceOutput:
    """The `set_reference` tool's output, rounded like the report (Decision 13)."""
    levels = reference.levels
    return SetReferenceOutput(
        path=str(reference.path),
        integrated_lufs=_db(levels.integrated_lufs),
        loudness_match_gain_db=round(loudness_match_gain_db, 2),
        crest_db=_db(levels.crest_db),
        width=None if levels.width is None else round(levels.width, 3),
        band_energies=[
            BandEnergy(low_hz=b.low_hz, high_hz=b.high_hz, energy_db=_db(b.energy_db))
            for b in reference.bands.energies
        ],
    )
