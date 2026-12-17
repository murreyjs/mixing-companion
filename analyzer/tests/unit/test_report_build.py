"""The report builder: measures every track into a 0.3.0 mix report (F4 plan Phase 7, REQ-8,
goals.md Decision 13), with findings, the summary/full split and rounding (F5 plan Phase 4,
REQ-8, goals.md Decisions 1, 2, 12, 13 and 16)."""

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
from mixcompanion.measures.bands import BAND_ENERGIES, BANDS, band_blocks
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import HOP_SECONDS, LOUDNESS
from mixcompanion.measures.regions import REGIONS, region_energies_db
from mixcompanion.measures.stereo import STEREO
from mixcompanion.measures.transients import TRANSIENTS
from mixcompanion.relations.masking import MASKING_VERSION
from mixcompanion.relations.reference import (
    REFERENCE_VERSION,
    ReferenceSummary,
    measure_levels,
)
from mixcompanion.report.build import (
    FINDING_VERSIONS,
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
    assert report.schema_version == SCHEMA_VERSION == "0.4.0"
    assert meta.report_id == REPORT_ID
    assert meta.analyzer_version == mixcompanion.__version__
    assert meta.created_at == datetime(2026, 12, 13, 10, 30, 15, tzinfo=UTC)
    assert meta.snapshot_hash == snapshot_hash(snapshot)
    assert list(meta.measure_versions) == [
        *(m.name for m in REGISTRY),
        "reference_delta",
        "findings",
    ]
    assert {v.status.value for v in meta.measure_versions.values()} == {"placeholder"}
    assert meta.capture.mode is Mode.offline and meta.capture.probes == []
    assert meta.goal == "Kick louder than bass"
    assert meta.section == build_section(frames=2 * RATE, sample_rate=RATE, tempo=120.0)
    assert report.deltas is None


def test_created_at_is_utc_to_the_second_ending_in_z() -> None:
    report, _ = _report([_sine()])
    assert _dumped(report)["meta"]["created_at"] == "2026-12-13T10:30:15Z"


def test_tracks_carry_their_snapshot_ref_and_kind_in_order() -> None:
    report, snapshot = _report([_sine(), _clicks(), _sine(channels=2)], master=True)
    assert [t.track_ref for t in report.tracks] == [t.track_ref for t in snapshot.tracks]
    assert [t.kind for t in report.tracks][-1] is TrackKind.master
    assert all(t.probe_position is None for t in report.tracks)


def _r(value: float | None, places: int) -> float | None:
    return None if value is None else round(value, places)


def test_summary_holds_every_measure_rounded() -> None:
    sine, clicks = _sine(), _clicks()
    report, _ = _report([sine, clicks])
    summary = report.tracks[0].summary
    loudness = LOUDNESS.measure(sine)
    assert summary.integrated_lufs == _r(loudness.integrated_lufs, 2)
    assert summary.short_term_lufs_max == _r(loudness.short_term_lufs_max, 2)
    assert summary.peak_dbfs == -6.02
    assert summary.crest_db == 3.01
    assert summary.width is None and summary.correlation is None  # mono
    assert summary.band_energies == []  # Decision 2: bands only with detail=full
    hits = TRANSIENTS.measure(clicks)
    stats = report.tracks[1].summary.transients
    assert (stats.count, stats.rate_per_second, stats.strength_db) == (
        hits.count,
        _r(hits.rate_per_second, 2),
        _r(hits.strength_db, 2),
    )
    assert stats.count > 0


def test_stereo_track_has_width_and_correlation() -> None:
    audio = _sine(channels=2)
    report, _ = _report([audio])
    stereo = STEREO.measure(audio)
    summary = report.tracks[0].summary
    assert (summary.correlation, summary.width) == (
        _r(stereo.correlation, 3),
        _r(stereo.width, 3),
    )


def test_summary_detail_has_no_series_and_full_adds_short_term_loudness() -> None:
    audio = _sine(seconds=4.0)
    summary, _ = _report([audio])
    assert summary.tracks[0].detail is None
    full, _ = _report([audio], detail="full")
    detail = full.tracks[0].detail
    assert detail is not None
    assert detail.short_term_lufs.hop_seconds == HOP_SECONDS
    assert detail.short_term_lufs.values == [
        _r(v, 2) for v in LOUDNESS.measure(audio).short_term_lufs
    ]


def test_full_detail_fills_bands_and_regions() -> None:
    audio = _sine()
    full, _ = _report([audio], detail="full")
    track = full.tracks[0]
    bands = [
        (b.low_hz, b.high_hz, _r(b.energy_db, 2)) for b in BAND_ENERGIES.measure(audio).energies
    ]
    assert [(b.low_hz, b.high_hz, b.energy_db) for b in track.summary.band_energies] == bands
    assert len(track.summary.band_energies) == len(BANDS)
    assert track.detail is not None
    assert track.detail.band_energies == track.summary.band_energies
    regions = track.detail.region_energies
    assert regions is not None
    assert [(r.low_hz, r.high_hz) for r in regions] == [
        (round(r.low_hz, 1), round(r.high_hz, 1)) for r in REGIONS
    ]
    expected = region_energies_db(band_blocks(audio).whole_file)
    assert [r.energy_db for r in regions] == [
        None if np.isnan(e) else round(float(e), 2) for e in expected
    ]
    by_label = {r.label: e.energy_db for r, e in zip(REGIONS, regions, strict=True)}
    loudest = max(by_label, key=lambda k: by_label[k] or -999.0)
    assert loudest == "1000"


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


# --- findings (F5 Phase 4) -------------------------------------------------------------------


def _out_of_phase(seconds: float = 2.0, amplitude: float = 0.3) -> Audio:
    rng = np.random.default_rng(7)
    noise = amplitude * rng.standard_normal(round(seconds * RATE)) / 3
    return Audio(samples=np.stack([noise, -noise], axis=1), sample_rate=RATE)


def _squashed(seconds: float = 2.0) -> Audio:
    """A 1 kHz tone gated four times a second, its first 10 ms only 1.5 times its sustain:
    onsets of about 3.5 dB strength."""
    t = np.arange(round(seconds * RATE)) / RATE
    level = np.zeros(t.size)
    period = RATE // 4
    for start in range(0, t.size, period):
        level[start : start + period - RATE // 20] = 0.1
        level[start : start + 480] = 0.15
    return Audio(samples=(level * np.sin(2 * np.pi * 1000.0 * t))[:, None], sample_rate=RATE)


def test_finding_versions_are_placeholders_at_0_1_0() -> None:
    assert FINDING_VERSIONS == {
        "reference_delta": "0.1.0",
        "findings": "0.1.0",
    }
    report, _ = _report([_sine()])
    versions = report.meta.measure_versions
    assert {name: versions[name].version for name in FINDING_VERSIONS} == FINDING_VERSIONS
    assert {versions[name].status.value for name in FINDING_VERSIONS} == {"placeholder"}


def test_a_quiet_set_has_no_findings() -> None:
    report, _ = _report([_sine(), _clicks()])
    assert report.findings == []


def test_out_of_phase_track_gets_a_stereo_finding_with_its_key() -> None:
    report, snapshot = _report([_sine(), _out_of_phase()])
    (finding,) = [f for f in report.findings if f.type.value == "stereo"]
    ref = snapshot.tracks[1].track_ref
    assert finding.tracks == [ref]
    assert finding.key == f"stereo:correlation:{ref.lom_id}"
    assert finding.id == "f1"
    assert finding.value == -1.0 and finding.severity == 1.0


def test_weak_transients_get_a_transient_finding() -> None:
    report, snapshot = _report([_squashed(), _sine()])
    (finding,) = [f for f in report.findings if f.type.value == "transient"]
    assert finding.tracks == [snapshot.tracks[0].track_ref]
    assert finding.value < 6.0


def _limited(seconds: float = 2.0) -> Audio:
    """Clipped noise: a crest of about 4 dB."""
    rng = np.random.default_rng(3)
    noise = np.clip(0.5 * rng.standard_normal((round(seconds * RATE), 2)), -0.5, 0.5)
    return Audio(samples=noise, sample_rate=RATE)


def test_crest_uses_the_master_when_there_is_one() -> None:
    limited = _limited()
    report, snapshot = _report([_sine(channels=2), limited], master=True)
    (finding,) = [f for f in report.findings if f.type.value == "crest"]
    master = snapshot.tracks[-1].track_ref
    assert finding.tracks == [master]
    crest = CREST.measure(limited).crest_db
    assert crest is not None
    assert finding.value == round(crest, 2)


def test_without_a_master_the_mix_is_the_summed_tracks() -> None:
    a, b = _limited(), _limited()
    report, snapshot = _report([a, b])
    (finding,) = [f for f in report.findings if f.type.value == "crest"]
    assert finding.tracks == [t.track_ref for t in snapshot.tracks]
    assert finding.key == "crest:crest_db:-2+-1"
    summed = Audio(samples=a.samples + b.samples, sample_rate=RATE)
    crest = CREST.measure(summed).crest_db
    assert crest is not None
    assert finding.value == round(crest, 2)
    assert all(t.kind is not TrackKind.master for t in report.tracks)


def test_gains_change_the_summed_mix() -> None:
    a, b = _limited(), _sine(channels=2, amplitude=0.9)
    _, snapshot = _report([a, b])
    report, _ = _report([a, b], gains_db={snapshot.tracks[1].track_ref.lom_id: -20.0})
    (finding,) = [f for f in report.findings if f.type.value == "crest"]
    summed = Audio(samples=a.samples + b.samples * 10 ** (-20 / 20), sample_rate=RATE)
    crest = CREST.measure(summed).crest_db
    assert crest is not None
    assert finding.value == round(crest, 2)


def _many_findings() -> list[Audio]:
    return [_out_of_phase(amplitude=0.1 + 0.02 * i) for i in range(14)]


def test_default_report_caps_findings_at_12_and_full_keeps_them_all_with_the_same_ids() -> None:
    audios = _many_findings()
    summary, _ = _report(audios)
    full, _ = _report(audios, detail="full")
    assert len(summary.findings) == 12
    assert len(full.findings) > 12
    assert summary.findings == full.findings[:12]
    assert [f.id for f in full.findings] == [f"f{i}" for i in range(1, len(full.findings) + 1)]
    assert len({f.key for f in full.findings}) == len(full.findings)


def test_report_with_findings_validates_against_the_schema() -> None:
    for detail in ("summary", "full"):
        report, _ = _report([*_many_findings(), _squashed(), _limited()], detail=detail)
        assert report.findings
        assert schema_errors(MIX_REPORT_ID, _dumped(report)) == []


# --- masking (F5 Phase 5) --------------------------------------------------------------------


def _low_noise(seed: int, seconds: float = 2.0) -> Audio:
    """Mono noise between 56 and 71 Hz only (the 63 Hz third-octave), at -20 dBFS RMS."""
    frames = round(seconds * RATE)
    spectrum = np.fft.rfft(np.random.default_rng(seed).standard_normal(frames))
    freqs = np.fft.rfftfreq(frames, 1 / RATE)
    spectrum[(freqs < 56.0) | (freqs > 71.0)] = 0
    mono = np.fft.irfft(spectrum, n=frames)
    return Audio(samples=(0.1 * mono / np.sqrt(np.mean(mono**2)))[:, None], sample_rate=RATE)


def test_masking_is_off_by_default() -> None:
    """Phase 9: no masking finding and no masking version unless `masking=True`."""
    report, _ = _report([_low_noise(1), _low_noise(2)])
    assert [f for f in report.findings if f.type.value == "masking"] == []
    assert "masking" not in report.meta.measure_versions


def test_with_masking_the_version_is_the_relations() -> None:
    report, _ = _report([_low_noise(1), _low_noise(2)], masking=True)
    versions = report.meta.measure_versions
    assert list(versions)[-3:] == ["masking", "reference_delta", "findings"]
    assert versions["masking"].version == MASKING_VERSION
    assert versions["masking"].status.value == "placeholder"


def test_two_tracks_in_the_same_region_get_a_masking_finding() -> None:
    report, snapshot = _report([_low_noise(1), _low_noise(2)], masking=True)
    (finding,) = [f for f in report.findings if f.type.value == "masking"]
    assert finding.tracks == [t.track_ref for t in snapshot.tracks]
    assert finding.key == "masking:band_overlap:-2+-1:63"
    assert finding.band_hz is not None
    assert (finding.band_hz.low_hz, finding.band_hz.high_hz) == (44.7, 89.1)
    assert finding.measure == "band_overlap" and finding.unit == "ratio"
    assert finding.measure_version == MASKING_VERSION
    assert finding.value > 0.55  # above the target and severity 0.25
    assert not schema_errors(MIX_REPORT_ID, json.loads(report_json(report)))


def test_masking_skips_the_master() -> None:
    a, b = _low_noise(1), _low_noise(2)
    master = Audio(samples=a.samples + b.samples, sample_rate=RATE)
    report, snapshot = _report([a, b, master], master=True, masking=True)
    findings = [f for f in report.findings if f.type.value == "masking"]
    master_ref = snapshot.tracks[-1].track_ref
    assert [f.key for f in findings] == ["masking:band_overlap:-2+-1:63"]
    assert all(master_ref not in f.tracks for f in findings)


def test_gains_db_applies_to_masking() -> None:
    a, b = _low_noise(1), _low_noise(2)
    _, snapshot = _report([a, b])
    quieter = {snapshot.tracks[1].track_ref.lom_id: -20.0}
    assert [f for f in _report([a, b], masking=True)[0].findings if f.type.value == "masking"]
    report, _ = _report([a, b], gains_db=quieter, masking=True)
    assert [f for f in report.findings if f.type.value == "masking"] == []


# --- the reference (Phase 6, Decisions 9 and 10) ----------------------------------------------


def _ref(audio: Audio, name: str = "ref.wav") -> ReferenceSummary:
    return ReferenceSummary(
        path=Path(name),
        sample_rate=audio.sample_rate,
        levels=measure_levels(audio),
        bands=BAND_ENERGIES.measure(audio),
    )


def _quieter(audio: Audio, gain_db: float) -> Audio:
    return Audio(samples=audio.samples * 10 ** (gain_db / 20), sample_rate=audio.sample_rate)


def _of(report: MixReport, kind: str) -> list[Any]:
    return [f for f in report.findings if f.type.value == kind]


def test_the_reference_delta_version_is_the_relations() -> None:
    assert FINDING_VERSIONS["reference_delta"] == REFERENCE_VERSION


def test_without_a_reference_meta_has_none() -> None:
    report, _ = _report([_sine()])
    assert report.meta.reference is None
    assert "reference" not in _dumped(report)["meta"]


def test_a_reference_like_the_mix_sets_meta_and_raises_no_reference_finding() -> None:
    track, master = _sine(channels=2), _sine(channels=2)
    report, _ = _report([track, master], master=True, reference=_ref(master, "refs/a.wav"))
    assert report.meta.reference is not None
    assert report.meta.reference.path == str(Path("refs/a.wav"))  # the OS's own separator
    assert report.meta.reference.loudness_match_gain_db == 0.0
    assert [f for f in report.findings if f.compare_to.root.kind == "reference"] == []


def test_a_quieter_reference_is_matched_and_flags_the_mix_as_loud() -> None:
    track, master = _sine(channels=2), _sine(channels=2)
    report, snapshot = _report([track, master], master=True, reference=_ref(_quieter(master, -6.0)))
    assert report.meta.reference is not None
    assert report.meta.reference.loudness_match_gain_db == pytest.approx(6.0, abs=0.01)
    (loud,) = _of(report, "loudness")
    assert loud.tracks == [snapshot.tracks[-1].track_ref]
    assert loud.compare_to.root.kind == "reference"
    assert loud.delta == pytest.approx(6.0, abs=0.01)
    # Matched by the gain, the regions agree, so there's no reference delta.
    assert _of(report, "reference_delta") == []
    assert schema_errors(MIX_REPORT_ID, _dumped(report)) == []


def test_meta_gain_rounds_like_every_db_value() -> None:
    track, master = _sine(channels=2), _sine(channels=2)
    report, _ = _report([track, master], master=True, reference=_ref(_quieter(master, -3.333)))
    assert report.meta.reference is not None
    gain = report.meta.reference.loudness_match_gain_db
    assert gain == round(gain, 2)


def test_a_silent_reference_leaves_meta_empty_and_raises_nothing() -> None:
    silent = Audio(samples=np.zeros((2 * RATE, 2)), sample_rate=RATE)
    track, master = _sine(channels=2), _sine(channels=2)
    report, _ = _report([track, master], master=True, reference=_ref(silent))
    assert report.meta.reference is None
    assert [f for f in report.findings if f.compare_to.root.kind == "reference"] == []


def test_crest_compares_to_the_reference_when_one_is_set() -> None:
    limited = _limited()
    # Clicks have a far higher crest than the clipped noise, so the mix reads as squashed.
    report, _ = _report([_sine(channels=2), limited], master=True, reference=_ref(_clicks()))
    (crest,) = _of(report, "crest")
    assert crest.compare_to.root.kind == "reference"


def test_reference_delta_flags_a_region_the_mix_has_more_of() -> None:
    # The mix adds a 4 kHz tone the reference lacks; after matching loudness, 4000 stands out.
    t = np.arange(2 * RATE) / RATE
    base = 0.3 * np.sin(2 * np.pi * 1000.0 * t)
    hump = base + 0.3 * np.sin(2 * np.pi * 4000.0 * t)
    mix = Audio(samples=np.stack([hump, hump], axis=1), sample_rate=RATE)
    reference = Audio(samples=np.stack([base, base], axis=1), sample_rate=RATE)
    report, snapshot = _report([mix, mix], master=True, reference=_ref(reference))
    keys = [f.key for f in _of(report, "reference_delta")]
    master_id = snapshot.tracks[-1].track_ref.lom_id
    assert f"reference_delta:energy_db:{master_id}:4000" in keys


def test_without_a_master_the_reference_compares_to_the_summed_mix() -> None:
    a, b = _sine(channels=2, amplitude=0.4), _sine(channels=2, amplitude=0.4)
    summed = Audio(samples=a.samples + b.samples, sample_rate=RATE)
    report, snapshot = _report([a, b], reference=_ref(_quieter(summed, -6.0)))
    (loud,) = _of(report, "loudness")
    assert loud.tracks == [t.track_ref for t in snapshot.tracks]
    assert loud.key == "loudness:integrated_lufs:-2+-1"
    assert report.meta.reference is not None
    assert report.meta.reference.loudness_match_gain_db == pytest.approx(6.0, abs=0.01)
