"""The findings core (F5 REQ-7, goals.md Decisions 4, 11, 12 and 13). Stub for TDD RED."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import Finding, Type
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef
from mixcompanion.measures.regions import Region

DEFAULT_CAP = 12
MAX_FINDINGS = 50


@dataclass(frozen=True)
class Candidate:
    type: Type
    measure: str
    tracks: tuple[TrackRef, ...]
    value: float
    compare_kind: Literal["target", "reference"]
    compare_value: float
    unit: str
    threshold: float
    span: float
    measure_version: str
    region: Region | None = None

    @property
    def delta(self) -> float:
        raise NotImplementedError

    def severity(self) -> float:
        raise NotImplementedError

    def key(self) -> str:
        raise NotImplementedError


def round_for_unit(value: float, unit: str) -> float:
    raise NotImplementedError


def rank(candidates: Iterable[Candidate], *, cap: int) -> list[Finding]:
    raise NotImplementedError
