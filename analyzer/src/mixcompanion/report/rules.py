"""Finding rules (F5 REQ-6, goals.md Decision 11). Stub for TDD RED."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import TrackKind
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef
from mixcompanion.report.findings import Candidate

FINDINGS_VERSION = "0.0.0"


@dataclass(frozen=True)
class Limits:
    target: float
    threshold: float
    span: float


TRANSIENT = Limits(0.0, 0.0, 0.0)
MIN_ONSET_RATE = 0.0
CORRELATION = Limits(0.0, 0.0, 0.0)
CREST_TARGET = Limits(0.0, 0.0, 0.0)


@dataclass(frozen=True)
class TrackMeasures:
    ref: TrackRef
    kind: TrackKind
    crest_db: float | None
    correlation: float | None
    transient_rate: float
    transient_strength_db: float | None


@dataclass(frozen=True)
class MixMeasures:
    tracks: tuple[TrackRef, ...]
    is_master: bool
    crest_db: float | None
    correlation: float | None


@dataclass(frozen=True)
class MeasuredSet:
    tracks: tuple[TrackMeasures, ...]
    mix: MixMeasures


Rule = Callable[[MeasuredSet], list[Candidate]]
RULES: tuple[Rule, ...] = ()


def run_rules(measured: MeasuredSet) -> list[Candidate]:
    raise NotImplementedError
