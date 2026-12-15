"""The per-track and mix rules that need no relation: transient strength, stereo correlation and
crest against a target (F5 plan Phase 4, REQ-6, goals.md Decisions 1 and 11)."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from mixcompanion.audio import Audio
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import Type
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import TrackKind
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.regions import REGIONS
from mixcompanion.measures.stereo import STEREO
from mixcompanion.measures.transients import TRANSIENTS
from mixcompanion.relations.masking import MASKING_VERSION, RegionLevels
from mixcompanion.report.findings import Candidate
from mixcompanion.report.mix import sum_tracks
from mixcompanion.report.rules import (
    CORRELATION,
    CREST_TARGET,
    FINDINGS_VERSION,
    MASKING,
    MIN_ONSET_RATE,
    RULES,
    TRANSIENT,
    MeasuredSet,
    MixMeasures,
    TrackMeasures,
    run_rules,
)

RATE = 48_000
KICK = TrackRef(lom_id=-1, index=0, name="Kick")
KEYS = TrackRef(lom_id=-2, index=1, name="Keys")
MASTER = TrackRef(lom_id=-1000, index=0, name="Master")


def _track(
    ref: TrackRef = KICK, kind: TrackKind = TrackKind.audio, **values: object
) -> TrackMeasures:
    base = TrackMeasures(
        ref=ref,
        kind=kind,
        crest_db=15.0,
        correlation=None,
        transient_rate=2.0,
        transient_strength_db=9.0,
    )
    return replace(base, **values)  # pyright: ignore[reportArgumentType]


def _mix(**values: object) -> MixMeasures:
    base = MixMeasures(tracks=(MASTER,), is_master=True, crest_db=14.0, correlation=0.7)
    return replace(base, **values)  # pyright: ignore[reportArgumentType]


def _run(*tracks: TrackMeasures, mix: MixMeasures | None = None) -> list[Candidate]:
    master = _track(MASTER, TrackKind.master, correlation=0.7, transient_rate=0.5)
    return run_rules(MeasuredSet(tracks=(*tracks, master), mix=mix or _mix()))


def _firing(candidates: list[Candidate], kind: Type) -> list[Candidate]:
    return [c for c in candidates if c.type is kind and c.severity() > 0]


def test_constants_follow_decision_11() -> None:
    assert (TRANSIENT.target, TRANSIENT.threshold) == (6.0, 0.0)
    assert MIN_ONSET_RATE == 1.0
    assert (CORRELATION.target, CORRELATION.threshold) == (0.0, 0.2)
    assert (CREST_TARGET.target, CREST_TARGET.threshold) == (8.0, 0.0)
    assert (MASKING.target, MASKING.threshold, MASKING.span) == (0.4, 0.0, 0.6)
    assert all(limits.span > 0 for limits in (TRANSIENT, CORRELATION, CREST_TARGET, MASKING))
    assert FINDINGS_VERSION == "0.1.0"
    assert len(RULES) == 4


def test_a_quiet_set_has_no_finding() -> None:
    assert [c for c in _run(_track()) if c.severity() > 0] == []


# --- transient -------------------------------------------------------------------------------


def test_transient_fires_on_a_weak_track_with_onsets() -> None:
    (finding,) = _firing(_run(_track(transient_strength_db=4.3)), Type.transient)
    assert finding.tracks == (KICK,)
    assert (finding.measure, finding.unit) == ("strength_db", "dB")
    assert (finding.compare_kind, finding.compare_value) == ("target", TRANSIENT.target)
    assert finding.value == 4.3
    assert finding.measure_version == TRANSIENTS.version
    assert finding.region is None
    assert finding.key() == "transient:strength_db:-1"


def test_transient_is_quiet_just_above_its_threshold() -> None:
    just_above = TRANSIENT.target - TRANSIENT.threshold + 0.01
    assert _firing(_run(_track(transient_strength_db=just_above)), Type.transient) == []


def test_transient_needs_enough_onsets_and_a_strength() -> None:
    sparse = _track(transient_strength_db=3.0, transient_rate=MIN_ONSET_RATE - 0.01)
    none = _track(transient_strength_db=None, transient_rate=0.0)
    assert _firing(_run(sparse), Type.transient) == []
    assert _firing(_run(none), Type.transient) == []
    at_rate = _track(transient_strength_db=3.0, transient_rate=MIN_ONSET_RATE)
    assert len(_firing(_run(at_rate), Type.transient)) == 1


def test_transient_skips_the_master() -> None:
    master = _track(MASTER, TrackKind.master, transient_strength_db=3.0, transient_rate=4.0)
    candidates = run_rules(MeasuredSet(tracks=(master,), mix=_mix()))
    assert _firing(candidates, Type.transient) == []


# --- stereo correlation ----------------------------------------------------------------------


def test_correlation_fires_on_an_out_of_phase_track() -> None:
    (finding,) = _firing(_run(_track(KEYS, correlation=-0.89)), Type.stereo)
    assert finding.tracks == (KEYS,)
    assert (finding.measure, finding.unit) == ("correlation", "ratio")
    assert (finding.compare_kind, finding.compare_value) == ("target", CORRELATION.target)
    assert finding.measure_version == STEREO.version
    assert finding.key() == "stereo:correlation:-2"


def test_correlation_is_quiet_just_above_its_threshold_and_for_mono() -> None:
    just_above = CORRELATION.target - CORRELATION.threshold + 0.01
    assert _firing(_run(_track(KEYS, correlation=just_above)), Type.stereo) == []
    assert _firing(_run(_track(KEYS, correlation=None)), Type.stereo) == []


def test_correlation_fires_on_the_master_once() -> None:
    master = _track(MASTER, TrackKind.master, correlation=-0.5, transient_rate=0.0)
    candidates = run_rules(MeasuredSet(tracks=(master,), mix=_mix(correlation=-0.5)))
    (finding,) = _firing(candidates, Type.stereo)
    assert finding.tracks == (MASTER,)


def test_correlation_fires_on_a_summed_mix_naming_every_track() -> None:
    keys = _track(KEYS, correlation=0.1)
    kick = _track(KICK)
    mix = _mix(tracks=(KICK, KEYS), is_master=False, correlation=-0.6)
    (finding,) = _firing(run_rules(MeasuredSet(tracks=(kick, keys), mix=mix)), Type.stereo)
    assert finding.tracks == (KICK, KEYS)
    assert finding.key() == "stereo:correlation:-2+-1"


# --- crest against a target ------------------------------------------------------------------


def test_crest_fires_on_an_over_compressed_mix() -> None:
    (finding,) = _firing(_run(_track(), mix=_mix(crest_db=5.0)), Type.crest)
    assert finding.tracks == (MASTER,)
    assert (finding.measure, finding.unit) == ("crest_db", "dB")
    assert (finding.compare_kind, finding.compare_value) == ("target", CREST_TARGET.target)
    assert finding.measure_version == CREST.version
    assert finding.key() == "crest:crest_db:-1000"


def test_crest_is_quiet_just_above_its_threshold_and_ignores_tracks() -> None:
    just_above = CREST_TARGET.target - CREST_TARGET.threshold + 0.01
    assert _firing(_run(_track(), mix=_mix(crest_db=just_above)), Type.crest) == []
    assert _firing(_run(_track(crest_db=3.0)), Type.crest) == []
    assert _firing(_run(_track(), mix=_mix(crest_db=None)), Type.crest) == []


def test_rules_are_deterministic() -> None:
    tracks = (_track(transient_strength_db=4.0), _track(KEYS, correlation=-0.9))
    measured = MeasuredSet(tracks=tracks, mix=_mix(crest_db=6.0))
    assert run_rules(measured) == run_rules(measured)


# --- the summed mix (Decision 1) -------------------------------------------------------------


def _audio(samples: list[list[float]]) -> Audio:
    return Audio(samples=np.asarray(samples, dtype=np.float64), sample_rate=RATE)


def test_sum_of_mono_tracks_is_mono() -> None:
    mixed = sum_tracks([_audio([[0.1], [0.2]]), _audio([[0.3], [-0.1]])], [0.0, 0.0])
    assert mixed.sample_rate == RATE
    np.testing.assert_allclose(mixed.samples, [[0.4], [0.1]])


def test_mono_tracks_go_to_both_channels_when_any_track_is_stereo() -> None:
    mixed = sum_tracks([_audio([[0.1], [0.2]]), _audio([[0.3, -0.3], [0.0, 0.5]])], [0.0, 0.0])
    np.testing.assert_allclose(mixed.samples, [[0.4, -0.2], [0.2, 0.7]])


def test_gains_are_applied_before_summing() -> None:
    mixed = sum_tracks([_audio([[0.5]]), _audio([[0.5]])], [-6.0, 0.0])
    assert mixed.samples[0, 0] == pytest.approx(0.5 * 10 ** (-6 / 20) + 0.5)


def test_sum_needs_matching_tracks_and_gains() -> None:
    with pytest.raises(ValueError, match="no tracks"):
        sum_tracks([], [])
    with pytest.raises(ValueError, match="gain"):
        sum_tracks([_audio([[0.1]])], [])


# --- masking (Decisions 6 to 8) --------------------------------------------------------------

BASS = TrackRef(lom_id=-3, index=2, name="Bass")
R63 = [r.label for r in REGIONS].index("63")


def _levels(blocks_db: list[float], region: int | None = None) -> RegionLevels:
    """`blocks_db` in `region` (every region when None); the others silent (NaN)."""
    blocks = np.full((len(REGIONS), len(blocks_db)), np.nan)
    rows = slice(None) if region is None else region
    blocks[rows] = blocks_db
    whole = np.nanmax(blocks, axis=1, initial=-np.inf)
    return RegionLevels(blocks_db=blocks, whole_file_db=np.where(np.isinf(whole), np.nan, whole))


def _masking(*tracks: TrackMeasures) -> list[Candidate]:
    return [c for c in run_rules(MeasuredSet(tracks=tracks, mix=_mix())) if c.type is Type.masking]


def test_masking_fires_on_a_pair_overlapping_in_a_region() -> None:
    kick = _track(KICK, regions=_levels([-20.0] * 10, R63))
    bass = _track(BASS, regions=_levels([-22.0] * 8 + [-40.0] * 2, R63))
    (finding,) = _masking(kick, bass)
    assert finding.tracks == (KICK, BASS)
    assert (finding.measure, finding.unit) == ("band_overlap", "ratio")
    assert (finding.compare_kind, finding.compare_value) == ("target", MASKING.target)
    assert finding.value == pytest.approx(0.8)
    assert finding.region == REGIONS[R63]
    assert finding.measure_version == MASKING_VERSION
    assert finding.key() == "masking:band_overlap:-3+-1:63"
    assert finding.severity() == pytest.approx((0.8 - 0.4) / 0.6)


def test_masking_is_quiet_at_or_below_its_target() -> None:
    kick = _track(KICK, regions=_levels([-20.0] * 10, R63))
    bass = _track(BASS, regions=_levels([-22.0] * 4 + [-40.0] * 6, R63))
    assert _masking(kick, bass) == []


def test_masking_names_one_finding_per_pair_and_region() -> None:
    a = _track(KICK, regions=_levels([-20.0] * 4))
    b = _track(KEYS, regions=_levels([-21.0] * 4))
    c = _track(BASS, regions=_levels([-22.0] * 4))
    found = _masking(a, b, c)
    assert len(found) == 3 * len(REGIONS)
    assert len({f.key() for f in found}) == len(found)


def test_masking_skips_the_master_and_tracks_without_levels() -> None:
    kick = _track(KICK, regions=_levels([-20.0] * 4, R63))
    master = _track(MASTER, TrackKind.master, regions=_levels([-20.0] * 4, R63))
    unmeasured = _track(KEYS)
    assert _masking(kick, master, unmeasured) == []


def test_masking_applies_each_tracks_gain() -> None:
    kick = _track(KICK, regions=_levels([-20.0] * 4, R63))
    bass = _track(BASS, regions=_levels([-20.0] * 4, R63))
    assert len(_masking(kick, bass)) == 1
    assert _masking(kick, replace(bass, gain_db=-20.0)) == []
