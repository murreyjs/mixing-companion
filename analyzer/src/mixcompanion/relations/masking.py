"""Masking placeholder: band-energy overlap over time per pair of tracks and per octave region
(F5 REQ-4, goals.md Decisions 6 to 8; §6 Q10). Version 0.1.0, placeholder.

This docstring is the spec for any native port (ADR-005). The constants are Decision 6's
starting values. F5 Phase 7 found no denominator, window or floor that passes the fault suite:
at a 6 dB bass boost the bass sits about 8 dB under the kick's peaks in 63, the same relation
the clean mix's Pad has to the Keys' onsets in 500, so a level-proximity measure scores both
alike. The constants stay as they are until a model that tells them apart (§6 Q10), and the
suite's masking cases are strict xfails.

- **Input:** per track, its ten region energies (`measures.regions`) per 100 ms block and for
  the whole file, in dB with NaN for silence, and an optional `gain_db` (default 0) added to the
  block energies before anything is compared (Decision 8). Pan isn't modeled; channels are
  pooled, as in the band energies.
- **Prominent region:** a region whose whole-file energy is within `PROMINENCE_DB` (12 dB) of
  the track's loudest region. Gain doesn't change which regions are prominent, so quiet spill
  in a region a track barely reaches never counts.
- **Active block:** a block whose energy plus gain is above `FLOOR_DB` (-60 dBFS) in a
  prominent region.
- **Overlap:** a block where both tracks are active and their energies (with gains) are within
  `WINDOW_DB` (±6 dB, edge included) of each other.
- **Ratio:** overlapping blocks over blocks where either track is active. None (NaN in arrays)
  when either track is never active in the region, since then nothing can be masked. A track
  has no ratio with itself.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from mixcompanion.measures.bands import BandBlocks
from mixcompanion.measures.regions import REGIONS, region_energies_db

MASKING_VERSION = "0.1.0"
FLOOR_DB = -60.0
WINDOW_DB = 6.0
PROMINENCE_DB = 12.0


@dataclass(frozen=True, eq=False)
class RegionLevels:
    """One track's region energies in dB: `blocks_db` of shape (regions, blocks) and
    `whole_file_db` of shape (regions,), NaN where silent."""

    blocks_db: NDArray[np.float64]
    whole_file_db: NDArray[np.float64]

    @classmethod
    def from_blocks(cls, blocks: BandBlocks) -> RegionLevels:
        return cls(
            blocks_db=region_energies_db(blocks.mean_squares),
            whole_file_db=region_energies_db(blocks.whole_file),
        )


def overlap_ratios(
    levels: Sequence[RegionLevels], gains_db: Sequence[float] | None = None
) -> NDArray[np.float64]:
    """The overlap ratio for every pair of tracks and region, shape (tracks, tracks, regions),
    symmetric, with NaN where there is no ratio (the diagonal included)."""
    count = len(levels)
    if count == 0:
        return np.empty((0, 0, len(REGIONS)))
    gains = np.zeros(count) if gains_db is None else np.asarray(gains_db, dtype=np.float64)
    if gains.shape != (count,):
        raise ValueError(f"{gains.size} gains for {count} tracks")
    if len({level.blocks_db.shape for level in levels}) > 1:
        raise ValueError("tracks have different numbers of blocks")

    energy = np.stack([level.blocks_db for level in levels]) + gains[:, None, None]
    whole = np.stack([level.whole_file_db for level in levels])
    loudest = np.fmax.reduce(whole, axis=1)  # NaN only when every region is silent
    with np.errstate(invalid="ignore"):
        prominent = whole >= (loudest - PROMINENCE_DB)[:, None]
        active = (energy > FLOOR_DB) & prominent[:, :, None]  # (tracks, regions, blocks)
        close = np.abs(energy[:, None] - energy[None, :]) <= WINDOW_DB
    both = active[:, None] & active[None, :]
    either = (active[:, None] | active[None, :]).sum(axis=-1)
    overlap = (both & close).sum(axis=-1)

    ever = active.any(axis=-1)
    defined = ever[:, None] & ever[None, :]
    defined[np.arange(count), np.arange(count)] = False
    ratios = np.full(defined.shape, np.nan)
    np.divide(overlap, either, out=ratios, where=defined)
    return ratios
