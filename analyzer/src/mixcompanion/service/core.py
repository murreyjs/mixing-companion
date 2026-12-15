"""The tool functions behind the MCP server, free of MCP (F6 REQ-3 to REQ-6).

`run_analysis` is the one code path from files to a report: `mixcompanion analyze` and
`analyze_files` both call it. `Service` holds the report store and the session's reference.
The daemon is shared by every client and has no useful working folder, so it refuses relative
paths (goals.md Decision 7). Audio, snapshot and file errors become a `ServiceError` with the
same message.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from mixcompanion.audio import Audio, AudioError, AudioSet, read_audio, read_set
from mixcompanion.contracts.generated.mcp.v0.analyze_files_input_schema import AnalyzeFilesInput
from mixcompanion.contracts.generated.mcp.v0.get_report_input_schema import Detail as GetDetail
from mixcompanion.contracts.generated.mcp.v0.get_report_input_schema import GetReportInput
from mixcompanion.contracts.generated.mcp.v0.set_reference_input_schema import SetReferenceInput
from mixcompanion.contracts.generated.mcp.v0.set_reference_output_schema import (
    SetReferenceOutput,
)
from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_input_schema import (
    ValidateSuggestionsInput,
)
from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_output_schema import (
    ValidateSuggestionsOutput,
)
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    BandEnergy,
    GoalTarget,
    MixReport,
    Reference,
)
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot, TrackKind
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Track as SnapshotTrack
from mixcompanion.measures.bands import BAND_ENERGIES
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import LOUDNESS
from mixcompanion.measures.stereo import STEREO
from mixcompanion.report.build import Detail, build_report, trim_warnings
from mixcompanion.service.store import Inputs, ReferenceInput, ReportStore, ServiceError
from mixcompanion.session.offline import (
    DEFAULT_TEMPO,
    OfflineError,
    load_snapshot,
    match_tracks,
    synthetic_snapshot,
)
from mixcompanion.validator import validate

__all__ = ["Analysis", "CurrentReference", "Service", "ServiceError", "run_analysis"]

MIN_SECTION_SECONDS = 0.4
"""Integrated loudness needs at least one 400 ms block."""
MASTER_ROUTING = "Master"


@dataclass(frozen=True)
class CurrentReference:
    """The session's reference, as measured by `set_reference`."""

    path: str
    section: tuple[float, float] | None
    integrated_lufs: float | None


@dataclass(frozen=True)
class Analysis:
    report: MixReport
    snapshot: Snapshot
    warnings: list[str]
    """One per file cut to the common length."""
    mix_lufs: float | None


def _mix_audio(tracks: Sequence[tuple[SnapshotTrack, Audio]]) -> Audio:
    """The master track's audio, or else the tracks routed to Master summed (all of them if none
    is), so a track feeding a bus that's also given isn't counted twice."""
    for track, audio in tracks:
        if track.kind is TrackKind.master:
            return audio
    routed = [a for t, a in tracks if t.output_routing.type == MASTER_ROUTING] or [
        a for _, a in tracks
    ]
    channels = max(a.channels for a in routed)
    total = np.zeros((routed[0].frames, channels))
    for audio in routed:
        total += audio.samples  # a mono track broadcasts to both channels
    return Audio(total, routed[0].sample_rate)


def _gain(mix_lufs: float | None, reference_lufs: float | None) -> float:
    if mix_lufs is None or reference_lufs is None:
        return 0.0
    return mix_lufs - reference_lufs


def run_analysis(
    paths: Sequence[Path],
    *,
    master: Path | None = None,
    snapshot_path: Path | None = None,
    tempo: float | None = None,
    goal: str | None = None,
    goal_targets: Sequence[GoalTarget] = (),
    reference: CurrentReference | None = None,
    detail: Detail = "summary",
) -> Analysis:
    """Reads the files, ties them to snapshot tracks and builds the report. Raises AudioError,
    OfflineError or OSError."""
    if snapshot_path is not None and tempo is not None:
        raise OfflineError("tempo can't be used with a snapshot (the snapshot sets the tempo)")
    audio_set: AudioSet = read_set([*paths, *([master] if master else [])])
    if snapshot_path is None:
        snapshot = synthetic_snapshot(
            paths,
            master=master,
            tempo=tempo or DEFAULT_TEMPO,
            length_seconds=audio_set.frames / audio_set.sample_rate,
        )
    else:
        snapshot = load_snapshot(snapshot_path)
    tracks = list(zip(match_tracks(paths, snapshot, master=master), audio_set.audios, strict=True))
    mix_lufs = LOUDNESS.measure(_mix_audio(tracks)).integrated_lufs
    report = build_report(
        tracks,
        snapshot,
        goal=goal,
        goal_targets=goal_targets,
        reference=None
        if reference is None
        else Reference(
            path=reference.path,
            loudness_match_gain_db=_gain(mix_lufs, reference.integrated_lufs),
        ),
        detail=detail,
    )
    return Analysis(report, snapshot, trim_warnings(audio_set), mix_lufs)


def _absolute(path: str) -> Path:
    result = Path(path)
    if not result.is_absolute():
        raise ServiceError(f"{path}: the path must be absolute (the service has no working folder)")
    return result


def summary(report: MixReport) -> MixReport:
    """The report without per-track detail."""
    data = report.model_dump(mode="json", exclude_unset=True)
    for track in data["tracks"]:
        track.pop("detail", None)
    return MixReport.model_validate(data)


class Service:
    def __init__(self, store: ReportStore) -> None:
        self.store = store
        self.reference: CurrentReference | None = None

    def analyze_files(self, request: AnalyzeFilesInput) -> MixReport:
        """Measures the files, stores the full report with its inputs, and returns the summary."""
        paths = [_absolute(p.root) for p in request.paths]
        master = None if request.master_path is None else _absolute(request.master_path)
        snapshot_path = None if request.snapshot_path is None else _absolute(request.snapshot_path)
        goal_targets = tuple(request.goal_targets or ())
        try:
            analysis = run_analysis(
                paths,
                master=master,
                snapshot_path=snapshot_path,
                tempo=request.tempo,
                goal=request.goal,
                goal_targets=goal_targets,
                reference=self.reference,
                detail="full",
            )
        except (AudioError, OfflineError, OSError) as error:
            raise ServiceError(str(error)) from error
        inputs = Inputs(
            paths=tuple(str(p) for p in paths),
            master_path=request.master_path,
            snapshot_path=request.snapshot_path,
            tempo=request.tempo,
            goal=request.goal,
            goal_targets=goal_targets,
            reference=None
            if self.reference is None
            else ReferenceInput(self.reference.path, self.reference.section),
        )
        self.store.put(analysis.report, inputs, analysis.snapshot, mix_lufs=analysis.mix_lufs)
        return summary(analysis.report)

    def get_report(self, request: GetReportInput) -> MixReport:
        report = self.store.get(request.report_id).report
        return report if request.detail is GetDetail.full else summary(report)

    def set_reference(self, request: SetReferenceInput) -> SetReferenceOutput:
        """Measures the reference and makes it the session's. The loudness-match gain is the
        latest report's mix loudness minus the reference's, or 0 with no report yet."""
        path = _absolute(request.path)
        try:
            audio = read_audio(path)
        except AudioError as error:
            raise ServiceError(str(error)) from error
        section = None
        if request.section is not None:
            section = (request.section.start_seconds, request.section.end_seconds)
            audio = _cut(audio, *section)
        lufs = LOUDNESS.measure(audio).integrated_lufs
        latest = self.store.latest()
        self.reference = CurrentReference(str(path), section, lufs)
        return SetReferenceOutput(
            path=str(path),
            integrated_lufs=lufs,
            loudness_match_gain_db=_gain(None if latest is None else latest.mix_lufs, lufs),
            crest_db=CREST.measure(audio).crest_db,
            width=STEREO.measure(audio).width,
            band_energies=[
                BandEnergy(low_hz=b.low_hz, high_hz=b.high_hz, energy_db=b.energy_db)
                for b in BAND_ENERGIES.measure(audio).energies
            ],
        )

    def validate_suggestions(self, request: ValidateSuggestionsInput) -> ValidateSuggestionsOutput:
        """Checks each suggestion against the stored report and the snapshot it was measured
        with (REQ-6)."""
        stored = self.store.get(request.report_id)
        return validate(stored.report, stored.snapshot, request.suggestions)


def _cut(audio: Audio, start: float, end: float) -> Audio:
    length = audio.duration_seconds
    if end > length:
        raise ServiceError(
            f"{audio.path}: the section {start:g}-{end:g} s ends after the file ({length:.3f} s)"
        )
    if end - start < MIN_SECTION_SECONDS:
        raise ServiceError(
            f"{audio.path}: the section {start:g}-{end:g} s is shorter than "
            f"{MIN_SECTION_SECONDS * 1000:g} ms"
        )
    rate = audio.sample_rate
    return Audio(audio.samples[round(start * rate) : round(end * rate)], rate, audio.path)
