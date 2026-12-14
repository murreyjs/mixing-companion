"""The report builder: measures tracks into a mix report (F4 REQ-8, goals.md Decision 13).

`build_report` runs every registered measurement on every track and fills each track's summary.
Findings stay empty until F5. The section runs from 0 to the tracks' common length, with beats
from the snapshot's tempo. With `detail="full"`, each track also gets its short-term loudness
series (100 ms hop). `clock` and `new_id` are injected so tests are deterministic.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

import mixcompanion
from mixcompanion.audio import Audio, AudioSet
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    BandEnergy,
    Capture,
    GoalTarget,
    Meta,
    MixReport,
    Mode,
    Reference,
    Section,
    Series,
    Track,
    TrackDetail,
    TrackSummary,
    TransientStats,
)
from mixcompanion.contracts.generated.snapshot.v0 import snapshot_schema
from mixcompanion.measures import measure_versions
from mixcompanion.measures.bands import BAND_ENERGIES
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import HOP_SECONDS, LOUDNESS
from mixcompanion.measures.stereo import STEREO
from mixcompanion.measures.transients import TRANSIENTS
from mixcompanion.session.hashing import snapshot_hash

SCHEMA_VERSION = "0.3.0"
WARN_CUT_SECONDS = 0.010
"""Files cut by more than this to the common length get a warning (Decision 13)."""

Detail = Literal["summary", "full"]


def build_section(*, frames: int, sample_rate: int, tempo: float) -> Section:
    seconds = frames / sample_rate
    return Section(
        start_beats=0.0,
        end_beats=seconds * tempo / 60.0,
        start_seconds=0.0,
        end_seconds=seconds,
        tempo=tempo,
        sample_rate=sample_rate,
    )


def trim_warnings(audio_set: AudioSet) -> list[str]:
    """One warning per file cut by more than 10 ms to the common length."""
    rate = audio_set.sample_rate
    return [
        f"warning: {audio.path}: cut {cut / rate:.3f} s to the shortest file "
        f"({audio_set.frames / rate:.3f} s)"
        for audio, cut in zip(audio_set.audios, audio_set.trimmed_frames, strict=True)
        if cut / rate > WARN_CUT_SECONDS
    ]


def _track(ref: snapshot_schema.Track, audio: Audio, detail: Detail) -> Track:
    loudness = LOUDNESS.measure(audio)
    crest = CREST.measure(audio)
    bands = BAND_ENERGIES.measure(audio)
    transients = TRANSIENTS.measure(audio)
    stereo = STEREO.measure(audio)
    summary = TrackSummary(
        integrated_lufs=loudness.integrated_lufs,
        short_term_lufs_max=loudness.short_term_lufs_max,
        peak_dbfs=crest.peak_dbfs,
        crest_db=crest.crest_db,
        width=stereo.width,
        correlation=stereo.correlation,
        transients=TransientStats(
            count=transients.count,
            rate_per_second=transients.rate_per_second,
            strength_db=transients.strength_db,
        ),
        band_energies=[
            BandEnergy(low_hz=b.low_hz, high_hz=b.high_hz, energy_db=b.energy_db)
            for b in bands.energies
        ],
    )
    fields: dict[str, Any] = {}
    if detail == "full":
        fields["detail"] = TrackDetail(
            short_term_lufs=Series(hop_seconds=HOP_SECONDS, values=list(loudness.short_term_lufs))
        )
    return Track(track_ref=ref.track_ref, kind=ref.kind, summary=summary, **fields)


def _now() -> datetime:
    return datetime.now(UTC)


def build_report(
    tracks: Sequence[tuple[snapshot_schema.Track, Audio]],
    snapshot: snapshot_schema.Snapshot,
    *,
    goal: str | None = None,
    goal_targets: Sequence[GoalTarget] = (),
    reference: Reference | None = None,
    detail: Detail = "summary",
    clock: Callable[[], datetime] = _now,
    new_id: Callable[[], UUID] = uuid4,
) -> MixReport:
    """A report on `tracks`, each a snapshot track and its audio, all at one rate and length.
    `goal`, `goal_targets` and `reference` go into `meta` as given (F6)."""
    if not tracks:
        raise ValueError("no tracks to report on")
    audios = [audio for _, audio in tracks]
    if len({a.sample_rate for a in audios}) > 1:
        raise ValueError("tracks have different sample rates")
    if len({a.frames for a in audios}) > 1:
        raise ValueError("tracks have different lengths; cut them to the shortest first")
    meta_fields: dict[str, Any] = {}
    if goal is not None:
        meta_fields["goal"] = goal
    if reference is not None:
        meta_fields["reference"] = reference
    if goal_targets:
        meta_fields["goal_targets"] = list(goal_targets)
    meta = Meta(
        report_id=new_id(),
        analyzer_version=mixcompanion.__version__,
        created_at=clock().astimezone(UTC).replace(microsecond=0),
        measure_versions=measure_versions(),
        snapshot_hash=snapshot_hash(snapshot),
        section=build_section(
            frames=audios[0].frames, sample_rate=audios[0].sample_rate, tempo=snapshot.set.tempo
        ),
        capture=Capture(mode=Mode.offline, probes=[]),
        **meta_fields,
    )
    return MixReport(
        schema_version=SCHEMA_VERSION,
        meta=meta,
        tracks=[_track(ref, audio, detail) for ref, audio in tracks],
        findings=[],
    )


def report_json(report: MixReport) -> str:
    """The report as indented JSON. Fields left unset (the optional ones the schema doesn't allow
    as null, such as `goal` or `detail`) are left out; measured nulls are kept."""
    data = report.model_dump(mode="json", exclude_unset=True)
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
