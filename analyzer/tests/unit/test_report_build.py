"""The report builder: measures every track into a 0.2.0 mix report (F4 plan Phase 7, REQ-8,
goals.md Decision 13)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import pytest

import mixcompanion
from mixcompanion.audio import Audio, AudioSet
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import MixReport, Mode
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot, TrackKind
from mixcompanion.measures import REGISTRY
from mixcompanion.measures.bands import BAND_ENERGIES, BANDS
from mixcompanion.measures.loudness import HOP_SECONDS, LOUDNESS
from mixcompanion.measures.stereo import STEREO
from mixcompanion.measures.transients import TRANSIENTS
from mixcompanion.report.build import (
    SCHEMA_VERSION,
    build_report,
    build_section,
    report_json,
    trim_warnings,
)
from mixcompanion.session.hashing import snapshot_hash
from mixcompanion.session.offline import synthetic_snapshot
from tests.schemas import MIX_REPORT_ID, schema_errors

RATE = 48_000
REPORT_ID = UUID("12345678-1234-5678-1234-567812345678")
NOW = datetime(2026, 12, 13, 11, 30, 15, 987_654, tzinfo=timezone(timedelta(hours=1)))


def _clock() -> datetime:
    return NOW


def _new_id() -> UUID:
    return REPORT_ID


def _sine(seconds: float = 2.0, amplitude: float = 0.5, channels: int = 1) -> Audio:
    t = np.arange(round(seconds * RATE)) / RATE
    mono = amplitude * np.sin(2 * np.pi * 1000.0 * t)
    return Audio(samples=np.repeat(mono[:, None], channels, axis=1), sample_rate=RATE)


def _clicks(seconds: float = 2.0) -> Audio:
    samples = np.zeros((round(seconds * RATE), 1))
    for start in range(0, samples.shape[0] - RATE // 10, RATE // 4):
        samples[start : start + 480, 0] = 0.8 * np.exp(-np.arange(480) / 60.0)
    return Audio(samples=samples, sample_rate=RATE)


def _report(
    audios: list[Audio], *, master: bool = False, **kwargs: Any
) -> tuple[MixReport, Snapshot]:
    names = [Path(f"t{i}.wav") for i in range(len(audios) - int(master))]
    snapshot = synthetic_snapshot(
        names,
        master=Path("mix.wav") if master else None,
        length_seconds=audios[0].duration_seconds,
    )
    pairs = list(zip(snapshot.tracks, audios, strict=True))
    report = build_report(pairs, snapshot, clock=_clock, new_id=_new_id, **kwargs)
    return report, snapshot


def _dumped(report: MixReport) -> dict[str, Any]:
    return json.loads(report_json(report))


# --- section ---------------------------------------------------------------------------------


def test_section_runs_from_zero_to_the_common_length_in_seconds_and_beats() -> None:
    section = build_section(frames=3 * RATE, sample_rate=RATE, tempo=120.0)
    assert (section.start_seconds, section.end_seconds) == (0.0, 3.0)
    assert (section.start_beats, section.end_beats) == (0.0, 6.0)
    assert (section.tempo, section.sample_rate) == (120.0, RATE)


def test_section_beats_follow_the_tempo() -> None:
    assert build_section(frames=RATE, sample_rate=RATE, tempo=90.0).end_beats == pytest.approx(1.5)


def _set(*cut_frames: int) -> AudioSet:
    audios = tuple(
        Audio(np.zeros((RATE, 1)), RATE, Path(f"track{i}.wav")) for i in range(len(cut_frames))
    )
    return AudioSet(audios=audios, sample_rate=RATE, trimmed_frames=cut_frames)


def test_no_warning_when_at_most_10_ms_is_cut() -> None:
    assert trim_warnings(_set(0, 480, 1)) == []


def test_warning_names_each_file_cut_by_more_than_10_ms() -> None:
    warnings = trim_warnings(_set(0, 481, 4800))
    assert len(warnings) == 2
    assert "track1.wav" in warnings[0] and "track2.wav" in warnings[1]
    assert "0.100 s" in warnings[1]


# --- report ----------------------------------------------------------------------------------


def test_report_meta_is_filled_from_the_snapshot_registry_and_injected_clock() -> None:
    report, snapshot = _report([_sine(), _clicks()], goal="Kick louder than bass")
    meta = report.meta
    assert report.schema_version == SCHEMA_VERSION == "0.3.0"
    assert meta.report_id == REPORT_ID
    assert meta.analyzer_version == mixcompanion.__version__
    assert meta.created_at == datetime(2026, 12, 13, 10, 30, 15, tzinfo=UTC)
    assert meta.snapshot_hash == snapshot_hash(snapshot)
    assert list(meta.measure_versions) == [m.name for m in REGISTRY]
    assert {v.status.value for v in meta.measure_versions.values()} == {"placeholder"}
    assert meta.capture.mode is Mode.offline and meta.capture.probes == []
    assert meta.goal == "Kick louder than bass"
    assert meta.section == build_section(frames=2 * RATE, sample_rate=RATE, tempo=120.0)
    assert report.findings == []
    assert report.deltas is None


def test_created_at_is_utc_to_the_second_ending_in_z() -> None:
    report, _ = _report([_sine()])
    assert _dumped(report)["meta"]["created_at"] == "2026-12-13T10:30:15Z"


def test_tracks_carry_their_snapshot_ref_and_kind_in_order() -> None:
    report, snapshot = _report([_sine(), _clicks(), _sine(channels=2)], master=True)
    assert [t.track_ref for t in report.tracks] == [t.track_ref for t in snapshot.tracks]
    assert [t.kind for t in report.tracks][-1] is TrackKind.master
    assert all(t.probe_position is None for t in report.tracks)


def test_summary_holds_every_measure() -> None:
    sine, clicks = _sine(), _clicks()
    report, _ = _report([sine, clicks])
    summary = report.tracks[0].summary
    loudness = LOUDNESS.measure(sine)
    assert summary.integrated_lufs == loudness.integrated_lufs
    assert summary.short_term_lufs_max == loudness.short_term_lufs_max
    assert summary.peak_dbfs == pytest.approx(-6.0206, abs=1e-3)
    assert summary.crest_db == pytest.approx(3.0103, abs=1e-3)
    assert summary.width is None and summary.correlation is None  # mono
    assert [(b.low_hz, b.high_hz, b.energy_db) for b in summary.band_energies] == [
        (b.low_hz, b.high_hz, b.energy_db) for b in BAND_ENERGIES.measure(sine).energies
    ]
    assert len(summary.band_energies) == len(BANDS)
    hits = TRANSIENTS.measure(clicks)
    stats = report.tracks[1].summary.transients
    assert (stats.count, stats.rate_per_second, stats.strength_db) == (
        hits.count,
        hits.rate_per_second,
        hits.strength_db,
    )
    assert stats.count > 0


def test_stereo_track_has_width_and_correlation() -> None:
    audio = _sine(channels=2)
    report, _ = _report([audio])
    stereo = STEREO.measure(audio)
    summary = report.tracks[0].summary
    assert (summary.correlation, summary.width) == (stereo.correlation, stereo.width)


def test_summary_detail_has_no_series_and_full_adds_short_term_loudness() -> None:
    audio = _sine(seconds=4.0)
    summary, _ = _report([audio])
    assert summary.tracks[0].detail is None
    full, _ = _report([audio], detail="full")
    detail = full.tracks[0].detail
    assert detail is not None
    assert detail.short_term_lufs.hop_seconds == HOP_SECONDS
    assert detail.short_term_lufs.values == list(LOUDNESS.measure(audio).short_term_lufs)


def test_dumped_report_keeps_nulls_the_schema_allows_and_drops_absent_options() -> None:
    silent = Audio(samples=np.zeros((RATE, 2)), sample_rate=RATE)
    report, _ = _report([silent])
    data = _dumped(report)
    track = data["tracks"][0]
    assert track["summary"]["integrated_lufs"] is None
    assert track["summary"]["transients"]["strength_db"] is None
    assert "goal" not in data["meta"] and "reference" not in data["meta"]
    assert "detail" not in track and "probe_position" not in track
    assert "deltas" not in data
    assert schema_errors(MIX_REPORT_ID, data) == []


@pytest.mark.parametrize("detail", ["summary", "full"])
def test_report_validates_against_the_schema(detail: str) -> None:
    report, _ = _report(
        [_sine(), _clicks(), _sine(channels=2)], master=True, detail=detail, goal="x"
    )
    assert schema_errors(MIX_REPORT_ID, _dumped(report)) == []


def test_report_is_deterministic_apart_from_id_and_time() -> None:
    audios = [_sine(), _clicks()]
    assert report_json(_report(audios)[0]) == report_json(_report(audios)[0])


def test_report_json_is_indented() -> None:
    report, _ = _report([_sine()])
    text = report_json(report)
    assert text.startswith("{\n  ")
    assert text.endswith("}\n")


def test_tracks_must_share_length_and_rate_and_not_be_empty() -> None:
    snapshot = synthetic_snapshot([Path("a.wav"), Path("b.wav")], length_seconds=1.0)
    a, b = snapshot.tracks
    kwargs: dict[str, Any] = {"clock": _clock, "new_id": _new_id}
    with pytest.raises(ValueError, match="no tracks"):
        build_report([], snapshot, **kwargs)
    with pytest.raises(ValueError, match="length"):
        build_report([(a, _sine(1.0)), (b, _sine(2.0))], snapshot, **kwargs)
    other_rate = Audio(np.zeros((44_100, 1)), 44_100)
    with pytest.raises(ValueError, match="sample rate"):
        build_report([(a, Audio(np.zeros((44_100, 1)), RATE)), (b, other_rate)], snapshot, **kwargs)
