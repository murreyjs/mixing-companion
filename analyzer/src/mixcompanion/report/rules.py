"""Finding rules (F5 REQ-6, goals.md Decisions 1 and 11). Rule set version 0.1.0, placeholder.

This docstring is the spec for any native port (ADR-005). Each rule maps the measured set to
candidates (see `report.findings`); a rule raises a candidate only when the value is on the bad
side of its target, and ranking drops those within the threshold (severity 0). The constants
were tuned against the fault suite in F5 Phase 7 (goals.md Decisions 6 and 11). Changing one
bumps `FINDINGS_VERSION`.

**Masking is off by default (F5 Phase 9).** The placeholder can't pass the fault suite and
fires on a clean mix, so `masking_rule` is in `DEFERRED_RULES`, not `RULES`, and runs only with
`run_rules(masking=True)`. F5b (Masking model) turns it back on once a model passes the suite.

- **The mix (Decision 1):** the master track when the set has one; otherwise the non-master
  tracks summed with their gains (`report.mix`), whose findings name every summed track.
- **transient** (`strength_db`, dB, vs a target of `TRANSIENT.target` = 6 dB): every non-master
  track with at least `MIN_ONSET_RATE` (1) onsets per second whose median strength is below the
  target. Threshold 0, span 4 dB.
- **stereo** (`correlation`, ratio, vs a target of 0): every stereo track (the master included)
  with a correlation below the target, and the summed mix when there is no master. Threshold
  0.2, so it fires below -0.2; span 0.5.
- **crest** (`crest_db`, dB, vs a target of 8 dB): the mix, when its crest is below the target
  (over-compressed) and no reference is set. Threshold 0, span 4 dB.
- **masking** (deferred; `band_overlap`, ratio, vs a target of `MASKING.target` = 0.4): every
  pair of non-master tracks with region levels, per octave region whose overlap ratio
  (`relations.masking`, each track's `gain_db` applied) is above the target. The finding names
  the pair, in set order, and the region. Threshold 0, span 0.6, so full overlap is severity 1.

Against the reference (Decision 10): these run only when a reference is set and both the mix and
the reference have an integrated loudness (`relations.reference`). Each compares the mix to the
reference in either direction, since too much and too little are both a mismatch, and names the
mix's tracks.

- **reference_delta** (`energy_db`, dB): per region with energy on both sides, the mix's region
  energy against the reference's plus the loudness-match gain. Threshold 3 dB, span 6 dB.
- **loudness** (`integrated_lufs`, LUFS): the raw integrated loudness. Threshold 2 LU, span 4.
- **crest** (`crest_db`, dB): the raw crest. Threshold 2 dB, span 4 dB. It replaces the crest
  target, so the crest key stays unique.
- **stereo** (`width`, ratio): the raw width, when both sides have one. Threshold 0.05, span
  0.2 (Phase 7: a typical width is about 0.15, so 0.1 let two thirds of the image go first).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import Type
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import TrackKind
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import LOUDNESS
from mixcompanion.measures.regions import REGIONS, Region
from mixcompanion.measures.stereo import STEREO
from mixcompanion.measures.transients import TRANSIENTS
from mixcompanion.relations.masking import MASKING_VERSION, RegionLevels, overlap_ratios
from mixcompanion.relations.reference import REFERENCE_VERSION, Levels, reference_delta
from mixcompanion.report.findings import Candidate

FINDINGS_VERSION = "0.1.0"


@dataclass(frozen=True)
class Limits:
    """A target, the distance from it at which a rule starts to fire, and the further distance
    at which its severity reaches 1."""

    target: float
    threshold: float
    span: float


TRANSIENT = Limits(target=6.0, threshold=0.0, span=4.0)
MIN_ONSET_RATE = 1.0
CORRELATION = Limits(target=0.0, threshold=0.2, span=0.5)
CREST_TARGET = Limits(target=8.0, threshold=0.0, span=4.0)
MASKING = Limits(target=0.4, threshold=0.0, span=0.6)
REFERENCE_DELTA = Limits(target=0.0, threshold=3.0, span=6.0)
LOUDNESS_REFERENCE = Limits(target=0.0, threshold=2.0, span=4.0)
CREST_REFERENCE = Limits(target=0.0, threshold=2.0, span=4.0)
WIDTH_REFERENCE = Limits(target=0.0, threshold=0.05, span=0.2)
"""For comparisons with the reference, `target` is the delta aimed for (none)."""


@dataclass(frozen=True)
class TrackMeasures:
    """One track's full-precision values the rules read. `regions` is None when the track's
    region levels weren't measured; `gain_db` is the gain relations apply (Decision 8)."""

    ref: TrackRef
    kind: TrackKind
    crest_db: float | None
    correlation: float | None
    transient_rate: float
    transient_strength_db: float | None
    regions: RegionLevels | None = None
    gain_db: float = 0.0


@dataclass(frozen=True)
class MixMeasures:
    """The mix's values: the master's, or the summed tracks' (`is_master` False). `levels` is
    what the reference rules compare; None when no reference is set."""

    tracks: tuple[TrackRef, ...]
    is_master: bool
    crest_db: float | None
    correlation: float | None
    levels: Levels | None = None


@dataclass(frozen=True)
class MeasuredSet:
    """The tracks, the mix and the reference's levels, if a reference is set."""

    tracks: tuple[TrackMeasures, ...]
    mix: MixMeasures
    reference: Levels | None = None


Rule = Callable[[MeasuredSet], list[Candidate]]


def _below_target(
    kind: Type,
    measure: str,
    tracks: tuple[TrackRef, ...],
    value: float,
    limits: Limits,
    unit: str,
    version: str,
) -> list[Candidate]:
    if value >= limits.target:
        return []
    return [
        Candidate(
            type=kind,
            measure=measure,
            tracks=tracks,
            value=value,
            compare_kind="target",
            compare_value=limits.target,
            unit=unit,
            threshold=limits.threshold,
            span=limits.span,
            measure_version=version,
        )
    ]


def transient_rule(measured: MeasuredSet) -> list[Candidate]:
    out: list[Candidate] = []
    for track in measured.tracks:
        strength = track.transient_strength_db
        if track.kind is TrackKind.master or strength is None:
            continue
        if track.transient_rate < MIN_ONSET_RATE:
            continue
        out += _below_target(
            Type.transient, "strength_db", (track.ref,), strength, TRANSIENT, "dB",
            TRANSIENTS.version,
        )  # fmt: skip
    return out


def correlation_rule(measured: MeasuredSet) -> list[Candidate]:
    sources: list[tuple[tuple[TrackRef, ...], float | None]] = [
        ((t.ref,), t.correlation) for t in measured.tracks
    ]
    if not measured.mix.is_master:
        sources.append((measured.mix.tracks, measured.mix.correlation))
    out: list[Candidate] = []
    for tracks, correlation in sources:
        if correlation is not None:
            out += _below_target(
                Type.stereo, "correlation", tracks, correlation, CORRELATION, "ratio",
                STEREO.version,
            )  # fmt: skip
    return out


def crest_target_rule(measured: MeasuredSet) -> list[Candidate]:
    mix = measured.mix
    if mix.crest_db is None or measured.reference is not None:
        return []
    return _below_target(
        Type.crest, "crest_db", mix.tracks, mix.crest_db, CREST_TARGET, "dB", CREST.version
    )


def masking_rule(measured: MeasuredSet) -> list[Candidate]:
    tracks = [
        t for t in measured.tracks if t.kind is not TrackKind.master and t.regions is not None
    ]
    levels = [t.regions for t in tracks if t.regions is not None]
    ratios = overlap_ratios(levels, gains_db=[t.gain_db for t in tracks])
    out: list[Candidate] = []
    hits: list[list[int]] = np.argwhere(ratios > MASKING.target).tolist()
    for i, j, r in hits:
        if i >= j:
            continue
        out.append(
            Candidate(
                type=Type.masking,
                measure="band_overlap",
                tracks=(tracks[i].ref, tracks[j].ref),
                value=float(ratios[i, j, r]),
                compare_kind="target",
                compare_value=MASKING.target,
                unit="ratio",
                threshold=MASKING.threshold,
                span=MASKING.span,
                measure_version=MASKING_VERSION,
                region=REGIONS[r],
            )
        )
    return out


def _vs_reference(
    kind: Type,
    measure: str,
    tracks: tuple[TrackRef, ...],
    value: float,
    reference_value: float,
    limits: Limits,
    unit: str,
    version: str,
    region: Region | None = None,
) -> Candidate:
    return Candidate(
        type=kind,
        measure=measure,
        tracks=tracks,
        value=value,
        compare_kind="reference",
        compare_value=reference_value,
        unit=unit,
        threshold=limits.threshold,
        span=limits.span,
        measure_version=version,
        region=region,
    )


def _matched(measured: MeasuredSet) -> tuple[Levels, Levels, float] | None:
    """The mix's and reference's levels and the gain, when there's a reference to compare to."""
    mix, reference = measured.mix.levels, measured.reference
    if mix is None or reference is None:
        return None
    delta = reference_delta(mix, reference)
    return None if delta is None else (mix, reference, delta.loudness_match_gain_db)


def reference_delta_rule(measured: MeasuredSet) -> list[Candidate]:
    matched = _matched(measured)
    if matched is None:
        return []
    mix, reference, gain = matched
    out: list[Candidate] = []
    for region, value, ref in zip(
        REGIONS, mix.region_db.tolist(), reference.region_db.tolist(), strict=True
    ):
        if math.isnan(value) or math.isnan(ref):
            continue
        out.append(
            _vs_reference(
                Type.reference_delta,
                "energy_db",
                measured.mix.tracks,
                value,
                ref + gain,
                REFERENCE_DELTA,
                "dB",
                REFERENCE_VERSION,
                region,
            )
        )
    return out


def loudness_reference_rule(measured: MeasuredSet) -> list[Candidate]:
    matched = _matched(measured)
    if matched is None:
        return []
    mix, reference, _ = matched
    if mix.integrated_lufs is None or reference.integrated_lufs is None:  # pragma: no cover
        return []  # _matched already needs both; this narrows the types.
    return [
        _vs_reference(
            Type.loudness,
            "integrated_lufs",
            measured.mix.tracks,
            mix.integrated_lufs,
            reference.integrated_lufs,
            LOUDNESS_REFERENCE,
            "LUFS",
            LOUDNESS.version,
        )
    ]


def crest_reference_rule(measured: MeasuredSet) -> list[Candidate]:
    matched = _matched(measured)
    if matched is None:
        return []
    mix, reference, _ = matched
    if mix.crest_db is None or reference.crest_db is None:  # pragma: no cover
        return []  # A loudness (which _matched needs) means audio, so a crest.
    return [
        _vs_reference(
            Type.crest,
            "crest_db",
            measured.mix.tracks,
            mix.crest_db,
            reference.crest_db,
            CREST_REFERENCE,
            "dB",
            CREST.version,
        )
    ]


def width_reference_rule(measured: MeasuredSet) -> list[Candidate]:
    matched = _matched(measured)
    if matched is None:
        return []
    mix, reference, _ = matched
    if mix.width is None or reference.width is None:
        return []
    return [
        _vs_reference(
            Type.stereo,
            "width",
            measured.mix.tracks,
            mix.width,
            reference.width,
            WIDTH_REFERENCE,
            "ratio",
            STEREO.version,
        )
    ]


RULES: tuple[Rule, ...] = (
    transient_rule,
    correlation_rule,
    crest_target_rule,
    reference_delta_rule,
    loudness_reference_rule,
    crest_reference_rule,
    width_reference_rule,
)


DEFERRED_RULES: tuple[Rule, ...] = (masking_rule,)
"""Rules that run only when asked for (Phase 9): they can't pass the fault suite yet."""


def run_rules(measured: MeasuredSet, *, masking: bool = False) -> list[Candidate]:
    """Every rule's candidates, in rule order, then the deferred masking rule's when `masking`."""
    rules = (*RULES, *DEFERRED_RULES) if masking else RULES
    return [candidate for rule in rules for candidate in rule(measured)]
