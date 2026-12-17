"""The findings core: severity, keys, ranking, ids, the cap and rounding (F5 plan Phase 4, REQ-7,
goals.md Decisions 4, 11, 12 and 13)."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    ReferenceComparison,
    TargetComparison,
    Type,
)
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef
from mixcompanion.measures.regions import REGIONS
from mixcompanion.report.findings import (
    DEFAULT_CAP,
    MAX_FINDINGS,
    Candidate,
    rank,
    round_for_unit,
)

KEY_PATTERN = re.compile(r"^[a-z_]+:[a-z][a-z0-9_]*:-?\d+(\+-?\d+)*(:\d+(\.\d+)?)?$")
"""Decision 4: `<type>:<measure>:<tracks>[:<region>]`."""

KICK = TrackRef(lom_id=22, index=1, name="Kick")
BASS = TrackRef(lom_id=23, index=2, name="Bass")
MASTER = TrackRef(lom_id=3, index=0, name="Master")
OFFLINE = TrackRef(lom_id=-2, index=1, name="Keys")
REGION_63 = next(r for r in REGIONS if r.label == "63")


def _candidate(**changes: object) -> Candidate:
    base = Candidate(
        type=Type.crest,
        measure="crest_db",
        tracks=(MASTER,),
        value=6.0,
        compare_kind="target",
        compare_value=8.0,
        unit="dB",
        threshold=0.0,
        span=4.0,
        measure_version="0.1.0",
    )
    return replace(base, **changes)  # pyright: ignore[reportArgumentType]


# --- severity --------------------------------------------------------------------------------


def test_severity_is_0_at_the_threshold_and_1_at_threshold_plus_span() -> None:
    at_threshold = _candidate(value=7.0, threshold=1.0)
    assert at_threshold.delta == pytest.approx(-1.0)
    assert at_threshold.severity() == 0.0
    assert _candidate(value=3.0, threshold=1.0).severity() == pytest.approx(1.0)
    assert _candidate(value=5.0, threshold=1.0).severity() == pytest.approx(0.5)


def test_severity_is_clamped_to_0_and_1() -> None:
    assert _candidate(value=7.5, threshold=1.0).severity() == 0.0
    assert _candidate(value=-20.0).severity() == 1.0


def test_severity_is_symmetric_in_the_sign_of_delta() -> None:
    below = _candidate(value=6.0)
    above = _candidate(value=10.0)
    assert below.delta == -above.delta
    assert below.severity() == above.severity() == pytest.approx(0.5)


# --- keys ------------------------------------------------------------------------------------


def test_key_follows_decision_4_for_a_single_track() -> None:
    key = _candidate().key()
    assert key == "crest:crest_db:3"
    assert KEY_PATTERN.match(key)


def test_pair_key_lists_lom_ids_ascending_and_ends_with_the_region_label() -> None:
    masking = _candidate(
        type=Type.masking,
        measure="band_overlap",
        tracks=(BASS, KICK),
        value=0.7,
        compare_value=0.4,
        unit="ratio",
        region=REGION_63,
    )
    assert masking.key() == "masking:band_overlap:22+23:63"
    assert KEY_PATTERN.match(masking.key())


def test_offline_ids_are_negative_and_sort_numerically() -> None:
    mix = _candidate(tracks=(TrackRef(lom_id=-1, index=0, name="a"), OFFLINE))
    assert mix.key() == "crest:crest_db:-2+-1"
    region = next(r for r in REGIONS if r.label == "31.5")
    stereo = _candidate(
        type=Type.reference_delta, measure="energy_db", tracks=(OFFLINE,), region=region
    )
    assert stereo.key() == "reference_delta:energy_db:-2:31.5"
    assert KEY_PATTERN.match(stereo.key())


def test_key_ignores_value_comparison_and_thresholds() -> None:
    base = _candidate()
    for other in (
        _candidate(value=1.0),
        _candidate(compare_kind="reference", compare_value=11.0),
        _candidate(threshold=2.0, span=8.0),
    ):
        assert other.key() == base.key()


# --- ranking, ids and cap --------------------------------------------------------------------


def test_rank_orders_by_severity_and_numbers_ids_in_that_order() -> None:
    low = _candidate(tracks=(KICK,), value=7.0)  # 0.25
    high = _candidate(tracks=(BASS,), value=4.0)  # 1.0
    mid = _candidate(tracks=(MASTER,), value=6.0)  # 0.5
    findings = rank([low, high, mid], cap=DEFAULT_CAP)
    assert [f.id for f in findings] == ["f1", "f2", "f3"]
    assert [f.key for f in findings] == [high.key(), mid.key(), low.key()]
    assert [f.severity for f in findings] == [1.0, 0.5, 0.25]


def test_rank_breaks_ties_by_key() -> None:
    a = _candidate(tracks=(BASS,))
    b = _candidate(tracks=(KICK,))
    c = _candidate(tracks=(MASTER,))
    assert [f.key for f in rank([b, c, a], cap=DEFAULT_CAP)] == sorted([a.key(), b.key(), c.key()])


def test_rank_drops_candidates_with_severity_0() -> None:
    quiet = _candidate(value=8.0)
    assert rank([quiet], cap=DEFAULT_CAP) == []


def test_cap_keeps_the_top_findings_with_the_same_ids_as_the_full_list() -> None:
    candidates = [
        _candidate(tracks=(TrackRef(lom_id=i, index=i, name=f"t{i}"),), value=8.0 - 0.1 * i)
        for i in range(1, 20)
    ]
    full = rank(candidates, cap=MAX_FINDINGS)
    capped = rank(candidates, cap=DEFAULT_CAP)
    assert DEFAULT_CAP == 12 and MAX_FINDINGS == 50
    assert len(full) == 19 and len(capped) == 12
    assert capped == full[:12]


def test_duplicate_keys_raise() -> None:
    with pytest.raises(ValueError, match="duplicate finding key"):
        rank([_candidate(), _candidate(value=5.0)], cap=DEFAULT_CAP)


# --- the finding and rounding ----------------------------------------------------------------


def test_finding_carries_every_field() -> None:
    (finding,) = rank(
        [_candidate(compare_kind="reference", compare_value=11.0, value=7.5)], cap=DEFAULT_CAP
    )
    assert finding.type is Type.crest
    assert finding.tracks == [MASTER]
    assert finding.band_hz is None
    assert finding.measure == "crest_db"
    assert finding.compare_to.root == ReferenceComparison(kind="reference", value=11.0)
    assert (finding.value, finding.delta, finding.unit) == (7.5, -3.5, "dB")
    assert finding.measure_version == "0.1.0"


def test_band_finding_has_the_region_edges() -> None:
    (finding,) = rank(
        [
            _candidate(
                type=Type.masking,
                measure="band_overlap",
                tracks=(KICK, BASS),
                value=0.72,
                compare_value=0.4,
                unit="ratio",
                threshold=0.0,
                span=0.4,
                region=REGION_63,
            )
        ],
        cap=DEFAULT_CAP,
    )
    assert finding.band_hz is not None
    assert (finding.band_hz.low_hz, finding.band_hz.high_hz) == (44.7, 89.1)
    assert finding.compare_to.root == TargetComparison(kind="target", value=0.4)
    assert finding.tracks == [KICK, BASS]


@pytest.mark.parametrize(
    ("unit", "value", "rounded"),
    [("dB", -3.14159, -3.14), ("LU", 2.005001, 2.01), ("ratio", 0.123456, 0.123)],
)
def test_round_for_unit(unit: str, value: float, rounded: float) -> None:
    assert round_for_unit(value, unit) == rounded


def test_finding_values_are_rounded_and_delta_matches_the_rounded_values() -> None:
    (finding,) = rank(
        [_candidate(value=6.123456, compare_value=8.004999, threshold=0.0, span=3.0)],
        cap=DEFAULT_CAP,
    )
    assert finding.value == 6.12
    assert finding.compare_to.root.value == 8.0
    assert finding.delta == pytest.approx(finding.value - finding.compare_to.root.value, abs=1e-12)
    assert finding.delta == -1.88
    assert finding.severity == 0.627  # (1.881543 / 3), to 0.001


def test_ratio_findings_round_to_three_places() -> None:
    (finding,) = rank(
        [
            _candidate(
                type=Type.stereo,
                measure="correlation",
                tracks=(OFFLINE,),
                value=-0.890113,
                compare_value=0.0,
                unit="ratio",
                threshold=0.2,
                span=0.5,
            )
        ],
        cap=DEFAULT_CAP,
    )
    assert (finding.value, finding.delta, finding.severity) == (-0.89, -0.89, 1.0)
