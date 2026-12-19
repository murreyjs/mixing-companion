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
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import GoalTarget, MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.measures.loudness import LOUDNESS
from mixcompanion.relations.reference import (
    ReferenceSummary,
    measure_reference_audio,
    set_reference_output,
)
from mixcompanion.report.build import Detail, build_report, summary_report, trim_warnings
from mixcompanion.report.mix import mix_audio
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


@dataclass(frozen=True)
class CurrentReference:
    """The session's reference, as measured by `set_reference`."""

    section: tuple[float, float] | None
    summary: ReferenceSummary


@dataclass(frozen=True)
class Analysis:
    report: MixReport
    snapshot: Snapshot
    warnings: list[str]
    """One per file cut to the common length."""
    mix_lufs: float | None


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
    reference: ReferenceSummary | None = None,
    detail: Detail = "summary",
) -> Analysis:
    """Reads the files, ties them to snapshot tracks and builds the report. The mix loudness is
    measured from the same mix the report compares a reference to (`report.mix`). Raises
    AudioError, OfflineError or OSError."""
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
    mix_lufs = LOUDNESS.measure(mix_audio(tracks)).integrated_lufs
    report = build_report(
        tracks, snapshot, goal=goal, goal_targets=goal_targets, reference=reference, detail=detail
    )
    return Analysis(report, snapshot, trim_warnings(audio_set), mix_lufs)


def _absolute(path: str) -> Path:
    result = Path(path)
    if not result.is_absolute():
        raise ServiceError(f"{path}: the path must be absolute (the service has no working folder)")
    return result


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
                reference=None if self.reference is None else self.reference.summary,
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
            else ReferenceInput(str(self.reference.summary.path), self.reference.section),
        )
        self.store.put(analysis.report, inputs, analysis.snapshot, mix_lufs=analysis.mix_lufs)
        return summary_report(analysis.report)

    def get_report(self, request: GetReportInput) -> MixReport:
        report = self.store.get(request.report_id).report
        return report if request.detail is GetDetail.full else summary_report(report)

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
        reference = measure_reference_audio(audio, path)
        latest = self.store.latest()
        self.reference = CurrentReference(section, reference)
        gain = _gain(None if latest is None else latest.mix_lufs, reference.levels.integrated_lufs)
        return set_reference_output(reference, gain)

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
