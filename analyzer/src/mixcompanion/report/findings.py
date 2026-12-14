"""The findings core: candidates, severity, keys, ranking, ids, the cap and rounding (F5 REQ-7,
goals.md Decisions 4, 11, 12 and 13).

This docstring is the spec for any native port (ADR-005).

- **Candidate:** what a rule raises: the finding type, the measured quantity (`measure`), the
  tracks it is about, an optional octave region, the value, what it is compared to (a target or
  the reference) and the rule's `threshold` and `span`. `delta = value - compare_value`.
- **Severity:** `min(1, max(0, (|delta| - threshold) / span))`: 0 at the threshold, 1 at
  threshold plus span. Rules only raise candidates whose delta points the bad way, so severity
  ignores the sign.
- **Key (frozen for F9):** `<type>:<measure>:<tracks>[:<region>]`. `<tracks>` is the tracks'
  `lom_id`s in ascending numeric order joined by `+`; `<region>` is the octave region label and
  is present only for band findings. A key never holds the value, comparison or severity, so a
  fault that grows or shrinks keeps its key. Keys are unique within a report; a duplicate is a
  bug and raises ValueError.
- **Ranking:** candidates with severity 0 are dropped. The rest are sorted by full-precision
  severity, highest first, ties by key ascending, and numbered `f1…fn` in that order. The
  default report keeps the first `DEFAULT_CAP` (12); `detail=full` keeps up to `MAX_FINDINGS`
  (50, the schema's limit), so a finding has the same id in both views.
- **Rounding (report boundary only):** values in dB or LU to 0.01, ratios (and severity) to
  0.001, region edges to 0.1 Hz. `value` and the comparison value are rounded first and `delta`
  is their difference, rounded again, so `value - compare_to.value = delta` holds in the report.
  Severity is computed from full precision, then rounded.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    Band,
    Comparison,
    Finding,
    ReferenceComparison,
    TargetComparison,
    Type,
)
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef
from mixcompanion.measures.regions import Region

DEFAULT_CAP = 12
MAX_FINDINGS = 50
_PLACES = {"dB": 2, "LU": 2, "LUFS": 2, "ratio": 3}
SEVERITY_PLACES = 3
HZ_PLACES = 1


@dataclass(frozen=True)
class Candidate:
    """A finding before ranking: full-precision values plus the rule's threshold and span."""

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
        return self.value - self.compare_value

    def severity(self) -> float:
        return min(1.0, max(0.0, (abs(self.delta) - self.threshold) / self.span))

    def key(self) -> str:
        ids = "+".join(str(i) for i in sorted(t.lom_id for t in self.tracks))
        key = f"{self.type.value}:{self.measure}:{ids}"
        return key if self.region is None else f"{key}:{self.region.label}"


def round_for_unit(value: float, unit: str) -> float:
    """`value` rounded to its unit's report precision (Decision 13). KeyError for an unknown
    unit."""
    return round(value, _PLACES[unit])


def _comparison(kind: Literal["target", "reference"], value: float) -> Comparison:
    if kind == "target":
        return Comparison(TargetComparison(kind="target", value=value))
    return Comparison(ReferenceComparison(kind="reference", value=value))


def _finding(index: int, candidate: Candidate) -> Finding:
    value = round_for_unit(candidate.value, candidate.unit)
    compare_value = round_for_unit(candidate.compare_value, candidate.unit)
    region = candidate.region
    # Set only for band findings: report_json leaves unset fields out, and band_hz isn't nullable.
    band: dict[str, Any] = (
        {}
        if region is None
        else {
            "band_hz": Band(
                low_hz=round(region.low_hz, HZ_PLACES), high_hz=round(region.high_hz, HZ_PLACES)
            )
        }
    )
    return Finding(
        id=f"f{index}",
        key=candidate.key(),
        type=candidate.type,
        tracks=list(candidate.tracks),
        measure=candidate.measure,
        value=value,
        compare_to=_comparison(candidate.compare_kind, compare_value),
        delta=round_for_unit(value - compare_value, candidate.unit),
        unit=candidate.unit,
        severity=round(candidate.severity(), SEVERITY_PLACES),
        measure_version=candidate.measure_version,
        **band,
    )


def rank(candidates: Iterable[Candidate], *, cap: int) -> list[Finding]:
    """The findings for `candidates`: severity-0 ones dropped, ranked, numbered and capped."""
    scored = [(c.severity(), c.key(), c) for c in candidates]
    keys = [key for _, key, _ in scored]
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        raise ValueError(f"duplicate finding key: {', '.join(duplicates)}")
    kept = sorted((s for s in scored if s[0] > 0), key=lambda s: (-s[0], s[1]))
    return [_finding(i, c) for i, (_, _, c) in enumerate(kept[: min(cap, MAX_FINDINGS)], start=1)]
