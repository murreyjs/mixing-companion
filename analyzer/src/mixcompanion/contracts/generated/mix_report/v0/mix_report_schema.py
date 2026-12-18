# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
)

from ...snapshot.v0 import snapshot_schema, track_ref_schema


class Status(StrEnum):
    """
    placeholder until the listening experiment validates the measurement.
    """

    placeholder = "placeholder"
    validated = "validated"


class MeasureVersion(BaseModel):
    """
    A measurement's version and whether listening has validated it (CLAUDE.md: placeholder until then).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    version: Annotated[str, Field(pattern="^\\d+\\.\\d+\\.\\d+$")]
    """
    Measurement version (semver).
    """
    status: Status
    """
    placeholder until the listening experiment validates the measurement.
    """


class Section(BaseModel):
    """
    The measured section of the arrangement.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    start_beats: Annotated[float, Field(ge=0.0)]
    """
    Start in beats.
    """
    end_beats: Annotated[float, Field(gt=0.0)]
    """
    End in beats.
    """
    start_seconds: Annotated[float, Field(ge=0.0)]
    """
    Start in seconds.
    """
    end_seconds: Annotated[float, Field(gt=0.0)]
    """
    End in seconds.
    """
    tempo: Annotated[float, Field(gt=0.0)]
    """
    Tempo in BPM during the section.
    """
    sample_rate: Annotated[int, Field(ge=1)]
    """
    Sample rate in Hz.
    """


class Mode(StrEnum):
    """
    raw: probe audio. features: probe feature frames (F11). offline: audio files (analyze_files).
    """

    raw = "raw"
    features = "features"
    offline = "offline"


class Reference(BaseModel):
    """
    The reference track, if one is set.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    path: Annotated[str, Field(min_length=1)]
    """
    Reference file path.
    """
    loudness_match_gain_db: float
    """
    Gain applied to the reference to match the mix's loudness before comparing.
    """


class Direction(StrEnum):
    """
    increase, decrease, match_reference, or target (reach target_value).
    """

    increase = "increase"
    decrease = "decrease"
    match_reference = "match_reference"
    target = "target"


class TransientStats(BaseModel):
    """
    Transient detection summary.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    count: Annotated[int, Field(ge=0)]
    """
    Transients detected in the section.
    """
    rate_per_second: Annotated[float, Field(ge=0.0)]
    """
    Transients per second.
    """
    strength_db: float | None = None
    """
    Median attack-to-sustain ratio in dB (docs/measurements.md). Null when no transient was detected. Added in 0.2.0.
    """


class Band(BaseModel):
    """
    A frequency band.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    low_hz: Annotated[float, Field(ge=0.0)]
    """
    Lower edge in Hz.
    """
    high_hz: Annotated[float, Field(gt=0.0)]
    """
    Upper edge in Hz.
    """


class BandEnergy(BaseModel):
    """
    Energy in one frequency band.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    low_hz: Annotated[float, Field(ge=0.0)]
    """
    Lower edge in Hz.
    """
    high_hz: Annotated[float, Field(gt=0.0)]
    """
    Upper edge in Hz.
    """
    energy_db: float | None
    """
    Band energy in dB.
    """


class Series(BaseModel):
    """
    Values at a fixed hop through the section.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    hop_seconds: Annotated[float, Field(gt=0.0)]
    """
    Time between values.
    """
    values: list[float | None]
    """
    One value per hop. Null where there is no value.
    """


class Type(StrEnum):
    """
    Finding type.
    """

    loudness = "loudness"
    crest = "crest"
    spectral_balance = "spectral_balance"
    transient = "transient"
    stereo = "stereo"
    masking = "masking"
    reference_delta = "reference_delta"


class ReferenceComparison(BaseModel):
    """
    Compared to the reference track.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["reference"]
    """
    Comparison kind.
    """
    value: float
    """
    The reference's value.
    """


class TargetComparison(BaseModel):
    """
    Compared to a target value.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["target"]
    """
    Comparison kind.
    """
    value: float
    """
    The target value.
    """


class Outcome(StrEnum):
    """
    What happened to the finding.
    """

    resolved = "resolved"
    improved = "improved"
    unchanged = "unchanged"
    worse = "worse"
    new = "new"


class DeltaItem(BaseModel):
    """
    How one finding changed.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    key: Annotated[str, Field(min_length=1)]
    """
    Finding key.
    """
    before: float | None
    """
    Value in the previous report. Null for a new finding.
    """
    after: float | None
    """
    Value in this report. Null for a resolved finding.
    """
    change: float | None
    """
    after minus before. Null when either is null.
    """
    outcome: Outcome
    """
    What happened to the finding.
    """
    before_id: Annotated[str | None, Field(pattern="^f[0-9]+$")] = None
    """
    The finding's report-local id in the previous report, when it's there. Added in 0.5.0.
    """
    after_id: Annotated[str | None, Field(pattern="^f[0-9]+$")] = None
    """
    The finding's report-local id in the this report, when it's there. Added in 0.5.0.
    """
    before_severity: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    """
    The finding's severity in the previous report, when it's there. Added in 0.5.0.
    """
    after_severity: Annotated[float | None, Field(ge=0.0, le=1.0)] = None
    """
    The finding's severity in the this report, when it's there. Added in 0.5.0.
    """


class DeltaNoteCode(StrEnum):
    """
    versions_differ: a measure_versions entry differs. tracks_differ: a track is in only one report. tracks_remapped: a track was matched by name, not LOM id. inputs_unchanged: no input file changed since the previous report.
    """

    versions_differ = "versions_differ"
    tracks_differ = "tracks_differ"
    tracks_remapped = "tracks_remapped"
    inputs_unchanged = "inputs_unchanged"


class GoalOutcome(StrEnum):
    """
    Whether the measure moved toward the target, away from it, stayed within noise, or couldn't be scored.
    """

    toward = "toward"
    away = "away"
    unchanged = "unchanged"
    unscored = "unscored"


class ProbeHealth(BaseModel):
    """
    Capture health for one probe (§4.2).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    probe_instance_id: UUID
    """
    Probe instance UUID.
    """
    track_ref: track_ref_schema.TrackRef
    dropped_frames: Annotated[int, Field(ge=0)]
    """
    Frames lost to ring buffer overflow.
    """
    sequence_gaps: Annotated[int, Field(ge=0)]
    """
    Gaps in frame sequence numbers.
    """


class GoalTarget(BaseModel):
    """
    One goal in measurable terms: what the user wants a measure to do (F6 goals.md Decision 4). The model proposes it in chat and sends what the user agreed to. Added in 0.4.0.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    measure: Annotated[str, Field(pattern="^[a-z][a-z0-9_]*$")]
    """
    Measurement name, as findings name it.
    """
    track: Annotated[str | None, Field(min_length=1)] = None
    """
    Track name. Absent means the whole mix.
    """
    band_hz: Band | None = None
    direction: Direction
    """
    increase, decrease, match_reference, or target (reach target_value).
    """
    target_value: float | None = None
    """
    The value to reach, when direction is target.
    """
    unit: Annotated[str | None, Field(min_length=1)] = None
    """
    Unit of target_value.
    """
    note: str | None = None
    """
    The user's words for this goal.
    """


class TrackSummary(BaseModel):
    """
    Summary measures. Null where a measure has no value, such as loudness of silence.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    integrated_lufs: float | None
    """
    Integrated loudness in LUFS.
    """
    short_term_lufs_max: float | None
    """
    Highest short-term loudness in LUFS.
    """
    peak_dbfs: float | None
    """
    Sample peak in dBFS.
    """
    crest_db: float | None
    """
    Crest factor (peak to RMS) in dB.
    """
    width: Annotated[float | None, Field(ge=0.0, le=1.0)]
    """
    Stereo width: 0 is mono, 1 is fully wide.
    """
    correlation: Annotated[float | None, Field(ge=-1.0, le=1.0)]
    """
    Left-right correlation, -1 to 1.
    """
    transients: TransientStats
    band_energies: list[BandEnergy]
    """
    Energy per frequency band. Empty in the default report since 0.3.0 (§4.1 budget); filled by get_report with detail=full.
    """


class TrackDetail(BaseModel):
    """
    Per-track detail, included only by get_report with detail=full (§4.1 budget).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    short_term_lufs: Series
    band_energies: list[BandEnergy] | None = None
    """
    Energy in each of the 31 third-octave bands, lowest first. Added in 0.3.0.
    """
    region_energies: list[BandEnergy] | None = None
    """
    Energy in each of the ten octave regions findings use, lowest first. Added in 0.3.0.
    """


class TrackComparison(BaseModel):
    """
    Compared to another track.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["track"]
    """
    Comparison kind.
    """
    track_ref: track_ref_schema.TrackRef
    value: float
    """
    The other track's value.
    """


class DeltaNote(BaseModel):
    """
    Why two re-measured reports may not be fully comparable. Added in 0.5.0.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    code: DeltaNoteCode
    message: Annotated[str, Field(min_length=1)]
    """
    What differs, for the user.
    """


class GoalDelta(BaseModel):
    """
    How one goal target's measure moved. Added in 0.5.0.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    target_index: Annotated[int, Field(ge=0)]
    """
    Index of the target in meta.goal_targets.
    """
    before: float | None
    """
    Measured value in the previous report. Null when it can't be read.
    """
    after: float | None
    """
    Measured value in this report. Null when it can't be read.
    """
    change: float | None
    """
    after minus before. Null when either is null.
    """
    unit: Annotated[str | None, Field(min_length=1)] = None
    """
    Unit of before and after.
    """
    outcome: GoalOutcome
    message: Annotated[str | None, Field(min_length=1)] = None
    """
    Why the target is unscored, or other context for the user.
    """


class Capture(BaseModel):
    """
    How the audio was captured.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    mode: Mode
    """
    raw: probe audio. features: probe feature frames (F11). offline: audio files (analyze_files).
    """
    probes: list[ProbeHealth]
    """
    Health of each probe used. Empty in offline mode.
    """


class Track(BaseModel):
    """
    Summary measures for one track. The mix bus is a track with kind master.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    track_ref: track_ref_schema.TrackRef
    kind: snapshot_schema.TrackKind
    probe_position: Annotated[int | None, Field(ge=0)] = None
    """
    Chain index of the probe on the track. Absent in offline mode.
    """
    summary: TrackSummary
    detail: TrackDetail | None = None


class Comparison(RootModel[ReferenceComparison | TargetComparison | TrackComparison]):
    root: Annotated[
        ReferenceComparison | TargetComparison | TrackComparison,
        Field(discriminator="kind"),
    ]
    """
    What the value is compared to.
    """


class Deltas(BaseModel):
    """
    Changes since the previous report (re-measure only).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    previous_report_id: UUID
    """
    The report this one re-measures.
    """
    items: list[DeltaItem]
    """
    One item per finding key in either report.
    """
    notes: list[DeltaNote] | None = None
    """
    Why the deltas may mislead: the reports aren't fully comparable. Deltas are computed anyway. Added in 0.5.0.
    """
    goals: list[GoalDelta] | None = None
    """
    One entry per meta.goal_targets item of this report, in order: the measured value before and after, and whether it moved toward the target. Added in 0.5.0.
    """


class Meta(BaseModel):
    """
    Report metadata.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    report_id: UUID
    """
    Report id. MCP tools take it to fetch, re-measure or validate against this report.
    """
    analyzer_version: Annotated[str, Field(pattern="^\\d+\\.\\d+\\.\\d+$")]
    """
    Analyzer version (semver).
    """
    created_at: AwareDatetime
    """
    When the report was built: UTC to the second, ending in Z.
    """
    measure_versions: dict[
        Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")], MeasureVersion
    ]
    """
    Version and validation status of every measurement used, by measurement name.
    """
    snapshot_hash: Annotated[str, Field(pattern="^sha256:[0-9a-f]{64}$")]
    """
    SHA-256 of the session snapshot the report was measured against.
    """
    section: Section
    capture: Capture
    goal: str | None = None
    """
    The user's goal, verbatim.
    """
    reference: Reference | None = None
    goal_targets: list[GoalTarget] | None = None
    """
    The user's goal as measurable targets. F6 stores and shows them; later features score against them. Added in 0.4.0.
    """


class Finding(BaseModel):
    """
    Something worth the LLM's attention. Suggestions cite findings by id (ADR-002).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    id: Annotated[str, Field(pattern="^f[0-9]+$")]
    """
    Report-local id the LLM cites, such as f3.
    """
    key: Annotated[str, Field(min_length=1)]
    """
    Stable across re-measures, built from type, tracks and band. Deltas are keyed by it.
    """
    type: Type
    """
    Finding type.
    """
    tracks: Annotated[list[track_ref_schema.TrackRef], Field(min_length=1)]
    """
    Tracks the finding is about.
    """
    band_hz: Band | None = None
    measure: Annotated[str, Field(pattern="^[a-z][a-z0-9_]*$")]
    """
    The quantity the finding is about, such as crest_db, band_overlap or energy_db. Snake_case.
    """
    value: float
    """
    Measured value.
    """
    compare_to: Comparison
    delta: float
    """
    value minus compare_to.value.
    """
    unit: str
    """
    Unit of value and delta, such as dB, LU or ratio.
    """
    severity: Annotated[float, Field(ge=0.0, le=1.0)]
    """
    How much it matters, 0 to 1. Used for ranking.
    """
    measure_version: Annotated[str, Field(pattern="^\\d+\\.\\d+\\.\\d+$")]
    """
    Version of the measurement or relation that produced the finding, as in meta.measure_versions.
    """


class MixReport(BaseModel):
    """
    What the analyzer measured, as the LLM reads it (docs/IMPLEMENTATION.md §4.1). Kept to a few KB: per-track detail only with get_report(detail=full).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    meta: Meta
    tracks: list[Track]
    """
    Measured tracks, the master track included.
    """
    findings: Annotated[list[Finding], Field(max_length=50)]
    """
    Findings, most severe first. Capped to keep the report small (§4.1).
    """
    deltas: Deltas | None = None
