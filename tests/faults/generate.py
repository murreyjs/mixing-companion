"""The synthetic-fault suite: a generated clean mix, one injected fault per case, and clean
controls (F5 goals.md REQ-10 and Decision 14, docs/IMPLEMENTATION.md §5).

    uv run --project analyzer python tests/faults/generate.py --out DIR [CASE ...]

Plain numpy only. It never imports analyzer code, so a fault can't be shaped to fit a
measurement. Expected findings are in expected.json and the fixture snapshot in snapshot.json.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

Signal = NDArray[np.float64]

SAMPLE_RATE = 48_000
SECONDS = 8.0
FRAMES = round(SAMPLE_RATE * SECONDS)
TRACK_NAMES: tuple[str, ...] = ("Kick", "Snare", "Hats", "Bass", "Keys", "Pad")
MASTER = "Master"
CLEAN_SEED = 1
OTHER_SEED = 2
REFERENCE_SEED = 3

REGIONS: dict[str, tuple[float, float]] = {}
"""The octave regions of F5 Decision 3: label -> (low Hz, high Hz)."""


@dataclass(frozen=True)
class Mix:
    """Tracks by name, each shaped (frames, channels), and the master, shaped (frames, 2)."""

    tracks: dict[str, Signal]
    master: Signal


Fault = Callable[[Mix], Mix]


def master(tracks: dict[str, Signal]) -> Signal:
    raise NotImplementedError


def clean_mix(seed: int) -> Mix:
    raise NotImplementedError


def reference(seed: int) -> Signal:
    raise NotImplementedError


def bass_boost_kick_region(mix: Mix, *, gain_db: float = 6.0) -> Mix:
    raise NotImplementedError


def squash_kick(mix: Mix) -> Mix:
    raise NotImplementedError


def compress_master(mix: Mix) -> Mix:
    raise NotImplementedError


def narrow_master(mix: Mix, *, side_gain_db: float = -12.0) -> Mix:
    raise NotImplementedError


def flip_keys_polarity(mix: Mix) -> Mix:
    raise NotImplementedError


def keys_high_mid_hump(mix: Mix, *, gain_db: float = 6.0) -> Mix:
    raise NotImplementedError


def hot_mix(mix: Mix, *, gain_db: float = 6.0) -> Mix:
    raise NotImplementedError


@dataclass(frozen=True)
class Case:
    name: str
    seed: int
    fault: Fault | None
    reference_seed: int | None

    def mix(self) -> Mix:
        raise NotImplementedError

    def reference(self) -> Signal | None:
        raise NotImplementedError


CASES: tuple[Case, ...] = ()


@dataclass(frozen=True)
class CaseFiles:
    tracks: list[Path]
    master: Path
    reference: Path | None


def write_case(name: str, out_dir: Path) -> CaseFiles:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
