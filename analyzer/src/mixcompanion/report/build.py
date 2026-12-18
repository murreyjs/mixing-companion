"""The report builder: measures tracks into a mix report (F4 REQ-8, goals.md Decision 13; F5
REQ-8, goals.md Decisions 1, 2, 12, 13 and 16).

`build_report` runs every registered measurement on every track, fills each track's summary,
runs the finding rules (`report.rules`) on the set and its mix, and ranks the candidates
(`report.findings`). The mix is the master track, or the other tracks summed with `gains_db`
(keyed by LOM id, default 0 dB) when there is none. The section runs from 0 to the tracks' common
length, with beats from the snapshot's tempo.

- **Default report:** `band_energies` is empty in every summary (the §4.1 size budget) and
  findings are capped at 12.
- **`detail="full"`:** each summary has its 31 band energies, each track gets a `detail` with
  its short-term loudness series (100 ms hop), band energies and ten region energies, and up to
  50 findings are kept, with the same ids as in the default report.
- **Reference (Decisions 9 and 10):** with a `reference`, the mix's levels are compared to it
  and `meta.reference` holds its path and the loudness-match gain, rounded to 0.01 dB. When
  either loudness is None there is no comparison and `meta.reference` is left out.
- **Masking (Phase 9):** off unless `masking=True`, since the placeholder fires on a clean mix.
  `meta.measure_versions` lists `masking` only when it ran.
- **Rounding (Decision 13):** values are rounded only here, at the report boundary: dB and LUFS
  to 0.01, onset rate to 0.01, width and correlation to 0.001. Measures and rules use full
  precision.

`clock` and `new_id` are injected so tests are deterministic.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

import mixcompanion
from mixcompanion.audio import Audio, AudioSet
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    BandEnergy,
    Capture,
    GoalTarget,
    MeasureVersion,
    Meta,
    MixReport,
    Mode,
    Reference,
    Section,
    Series,
    Status,
    Track,
    TrackDetail,
    TrackSummary,
    TransientStats,
)
from mixcompanion.contracts.generated.snapshot.v0 import snapshot_schema
from mixcompanion.measures import measure_versions
from mixcompanion.measures.bands import BandEnergiesResult, band_blocks, energies_from_blocks
from mixcompanion.measures.crest import CREST, CrestResult
from mixcompanion.measures.loudness import HOP_SECONDS, LOUDNESS, LoudnessResult
from mixcompanion.measures.regions import REGIONS
from mixcompanion.measures.stereo import STEREO, StereoResult
from mixcompanion.measures.transients import TRANSIENTS, TransientsResult
from mixcompanion.relations.masking import MASKING_VERSION, RegionLevels
from mixcompanion.relations.reference import (
    REFERENCE_VERSION,
    Levels,
    ReferenceSummary,
    measure_levels,
    reference_delta,
)
from mixcompanion.report.findings import DEFAULT_CAP, MAX_FINDINGS, rank
from mixcompanion.report.mix import sum_tracks
from mixcompanion.report.rules import (
    FINDINGS_VERSION,
    MeasuredSet,
    MixMeasures,
    TrackMeasures,
    run_rules,
)
from mixcompanion.session.hashing import snapshot_hash

SCHEMA_VERSION = "0.4.0"
WARN_CUT_SECONDS = 0.010
"""Files cut by more than this to the common length get a warning (Decision 13)."""

Detail = Literal["summary", "full"]
FINDING_VERSIONS: dict[str, str] = {
    "reference_delta": REFERENCE_VERSION,
    "findings": FINDINGS_VERSION,
}
"""The relations and the rule set in `meta.measure_versions` (Decision 16), listed whether or not
a reference is set, so every 0.3.0 report carries them. `masking` goes before them only when it
ran (Phase 9)."""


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


def _r(value: float | None, places: int) -> float | None:
    return None if value is None else round(value, places)


def _db(value: float | None) -> float | None:
    return _r(value, 2)


@dataclass(frozen=True)
class _Measured:
    """One track's full-precision measurements. `regions` holds the region energies per block
    and for the whole file, from the same filter pass as `bands`."""

    ref: snapshot_schema.Track
    loudness: LoudnessResult
    crest: CrestResult
    bands: BandEnergiesResult
    regions: RegionLevels
    region_db: list[float | None]
    transients: TransientsResult
    stereo: StereoResult


def _measure(ref: snapshot_schema.Track, audio: Audio) -> _Measured:
    blocks = band_blocks(audio)
    regions = RegionLevels.from_blocks(blocks)
    return _Measured(
        ref=ref,
        loudness=LOUDNESS.measure(audio),
        crest=CREST.measure(audio),
        bands=energies_from_blocks(blocks, audio.sample_rate),
        regions=regions,
        region_db=[None if math.isnan(v) else v for v in regions.whole_file_db.tolist()],
        transients=TRANSIENTS.measure(audio),
        stereo=STEREO.measure(audio),
    )


def _band_energies(measured: _Measured) -> list[BandEnergy]:
    return [
        BandEnergy(low_hz=b.low_hz, high_hz=b.high_hz, energy_db=_db(b.energy_db))
        for b in measured.bands.energies
    ]


def _track(measured: _Measured, detail: Detail) -> Track:
    loudness, crest, stereo, hits = (
        measured.loudness,
        measured.crest,
        measured.stereo,
        measured.transients,
    )
    full = detail == "full"
    summary = TrackSummary(
        integrated_lufs=_db(loudness.integrated_lufs),
        short_term_lufs_max=_db(loudness.short_term_lufs_max),
        peak_dbfs=_db(crest.peak_dbfs),
        crest_db=_db(crest.crest_db),
        width=_r(stereo.width, 3),
        correlation=_r(stereo.correlation, 3),
        transients=TransientStats(
            count=hits.count,
            rate_per_second=round(hits.rate_per_second, 2),
            strength_db=_db(hits.strength_db),
        ),
        band_energies=_band_energies(measured) if full else [],
    )
    fields: dict[str, Any] = {}
    if full:
        fields["detail"] = TrackDetail(
            short_term_lufs=Series(
                hop_seconds=HOP_SECONDS, values=[_db(v) for v in loudness.short_term_lufs]
            ),
            band_energies=_band_energies(measured),
            region_energies=[
                BandEnergy(
                    low_hz=round(region.low_hz, 1),
                    high_hz=round(region.high_hz, 1),
                    energy_db=_db(energy),
                )
                for region, energy in zip(REGIONS, measured.region_db, strict=True)
            ],
        )
    ref = measured.ref
    return Track(track_ref=ref.track_ref, kind=ref.kind, summary=summary, **fields)


def _mix(
    measured: Sequence[_Measured],
    audios: Sequence[Audio],
    gains_db: Mapping[int, float],
    with_levels: bool,
) -> MixMeasures:
    """Decision 1: the master's values, or those of the other tracks summed with their gains.
    The levels for the reference rules are filled only `with_levels`."""
    for m in measured:
        if m.ref.kind is snapshot_schema.TrackKind.master:
            levels = Levels(
                integrated_lufs=m.loudness.integrated_lufs,
                crest_db=m.crest.crest_db,
                width=m.stereo.width,
                region_db=m.regions.whole_file_db,
            )
            return MixMeasures(
                tracks=(m.ref.track_ref,),
                is_master=True,
                crest_db=m.crest.crest_db,
                correlation=m.stereo.correlation,
                levels=levels if with_levels else None,
            )
    refs = tuple(m.ref.track_ref for m in measured)
    summed = sum_tracks(audios, [gains_db.get(r.lom_id, 0.0) for r in refs])
    levels = measure_levels(summed) if with_levels else None
    return MixMeasures(
        tracks=refs,
        is_master=False,
        crest_db=levels.crest_db if levels else CREST.measure(summed).crest_db,
        correlation=STEREO.measure(summed).correlation,
        levels=levels,
    )


def _measured_set(
    measured: Sequence[_Measured],
    audios: Sequence[Audio],
    gains_db: Mapping[int, float],
    reference: ReferenceSummary | None,
) -> MeasuredSet:
    return MeasuredSet(
        tracks=tuple(
            TrackMeasures(
                ref=m.ref.track_ref,
                kind=m.ref.kind,
                crest_db=m.crest.crest_db,
                correlation=m.stereo.correlation,
                transient_rate=m.transients.rate_per_second,
                transient_strength_db=m.transients.strength_db,
                regions=m.regions,
                gain_db=gains_db.get(m.ref.track_ref.lom_id, 0.0),
            )
            for m in measured
        ),
        mix=_mix(measured, audios, gains_db, with_levels=reference is not None),
        reference=None if reference is None else reference.levels,
    )


def _reference_meta(measured: MeasuredSet, reference: ReferenceSummary | None) -> dict[str, Any]:
    if reference is None or measured.mix.levels is None or measured.reference is None:
        return {}
    delta = reference_delta(measured.mix.levels, measured.reference)
    if delta is None:
        return {}
    gain = round(delta.loudness_match_gain_db, 2)
    return {"reference": Reference(path=str(reference.path), loudness_match_gain_db=gain)}


def _now() -> datetime:
    return datetime.now(UTC)


def build_report(
    tracks: Sequence[tuple[snapshot_schema.Track, Audio]],
    snapshot: snapshot_schema.Snapshot,
    *,
    goal: str | None = None,
    goal_targets: Sequence[GoalTarget] = (),
    detail: Detail = "summary",
    gains_db: Mapping[int, float] | None = None,
    reference: ReferenceSummary | None = None,
    masking: bool = False,
    clock: Callable[[], datetime] = _now,
    new_id: Callable[[], UUID] = uuid4,
) -> MixReport:
    """A report on `tracks`, each a snapshot track and its audio, all at one rate and length.

    `gains_db` maps a track's LOM id to the gain the summed mix and masking apply to it
    (Decision 8). `reference` is a measured reference file (`relations.reference`). `masking`
    runs the deferred masking rule (Phase 9). `goal` and `goal_targets` go into `meta` as
    given (F6)."""
    if not tracks:
        raise ValueError("no tracks to report on")
    audios = [audio for _, audio in tracks]
    if len({a.sample_rate for a in audios}) > 1:
        raise ValueError("tracks have different sample rates")
    if len({a.frames for a in audios}) > 1:
        raise ValueError("tracks have different lengths; cut them to the shortest first")
    measured = [_measure(ref, audio) for ref, audio in tracks]
    measured_set = _measured_set(measured, audios, gains_db or {}, reference)
    meta_fields: dict[str, Any] = {} if goal is None else {"goal": goal}
    meta_fields.update(_reference_meta(measured_set, reference))
    if goal_targets:
        meta_fields["goal_targets"] = list(goal_targets)
    finding_versions = {"masking": MASKING_VERSION} if masking else {}
    finding_versions.update(FINDING_VERSIONS)
    versions = measure_versions()
    versions.update(
        {
            name: MeasureVersion(version=version, status=Status.placeholder)
            for name, version in finding_versions.items()
        }
    )
    meta = Meta(
        report_id=new_id(),
        analyzer_version=mixcompanion.__version__,
        created_at=clock().astimezone(UTC).replace(microsecond=0),
        measure_versions=versions,
        snapshot_hash=snapshot_hash(snapshot),
        section=build_section(
            frames=audios[0].frames, sample_rate=audios[0].sample_rate, tempo=snapshot.set.tempo
        ),
        capture=Capture(mode=Mode.offline, probes=[]),
        **meta_fields,
    )
    candidates = run_rules(measured_set, masking=masking)
    return MixReport(
        schema_version=SCHEMA_VERSION,
        meta=meta,
        tracks=[_track(m, detail) for m in measured],
        findings=rank(candidates, cap=MAX_FINDINGS if detail == "full" else DEFAULT_CAP),
    )


def summary_report(report: MixReport) -> MixReport:
    """The default report from a `detail="full"` one: no track `detail`, empty summary band
    energies, and the first `DEFAULT_CAP` findings, which keep their ids. It equals the report
    `build_report` gives with the default detail on the same input (F6 stores full reports)."""
    data = report.model_dump(mode="json", exclude_unset=True)
    for track in data["tracks"]:
        track.pop("detail", None)
        track["summary"]["band_energies"] = []
    data["findings"] = data["findings"][:DEFAULT_CAP]
    return MixReport.model_validate(data)


def report_json(report: MixReport) -> str:
    """The report as indented JSON. Fields left unset (the optional ones the schema doesn't allow
    as null, such as `goal` or `detail`) are left out; measured nulls are kept."""
    data = report.model_dump(mode="json", exclude_unset=True)
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
