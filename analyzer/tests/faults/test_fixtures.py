"""The fault suite's data files: expected.json (F5 REQ-11) and snapshot.json (REQ-12,
Decision 15)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from faults import generate as gen

from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot, TrackKind
from mixcompanion.session.offline import load_snapshot, match_tracks
from tests.schemas import MIX_REPORT_ID, REPO_ROOT, SNAPSHOT_ID, schema_errors, schema_registry

FAULTS_DIR = REPO_ROOT / "tests" / "faults"
EXPECTED = FAULTS_DIR / "expected.json"
SNAPSHOT = FAULTS_DIR / "snapshot.json"

FAULT_CASES = {
    "bass_boost_kick_region": ("masking", "band_overlap", ["Bass", "Kick"], "63"),
    "squash_kick": ("transient", "strength_db", ["Kick"], None),
    "compress_master": ("crest", "crest_db", ["Master"], None),
    "narrow_master": ("stereo", "width", ["Master"], None),
    "flip_keys_polarity": ("stereo", "correlation", ["Keys"], None),
    "keys_high_mid_hump": ("reference_delta", "energy_db", ["Master"], "4000"),
    "hot_mix": ("loudness", "integrated_lufs", ["Master"], None),
}
CONTROLS = ("clean_with_reference", "clean_no_reference", "clean_other_seed")
SECTION_5_TYPES = {"masking", "transient", "crest", "stereo", "reference_delta", "loudness"}


def _expected() -> dict[str, Any]:
    return json.loads(EXPECTED.read_text(encoding="utf-8"))


def _finding_types() -> set[str]:
    finding = schema_registry().contents(MIX_REPORT_ID)["$defs"]["Finding"]
    return set(finding["properties"]["type"]["enum"])


# --- expected.json ----------------------------------------------------------------------------


def test_expected_has_the_suite_threshold_and_every_case() -> None:
    expected = _expected()
    assert set(expected) == {"severity_threshold", "cases"}
    assert expected["severity_threshold"] == 0.25
    assert list(expected["cases"]) == [c.name for c in gen.CASES]


def test_controls_expect_nothing() -> None:
    cases = _expected()["cases"]
    for name in CONTROLS:
        assert cases[name] == [], name


@pytest.mark.parametrize("name", list(FAULT_CASES))
def test_each_fault_expects_its_finding(name: str) -> None:
    finding_type, measure, tracks, region = FAULT_CASES[name]
    expected: dict[str, Any] = {"type": finding_type, "measure": measure, "tracks": tracks}
    if region is not None:
        expected["region"] = region
    assert _expected()["cases"][name] == [expected]


def test_expected_entries_are_well_formed() -> None:
    types = _finding_types()
    names = {*gen.TRACK_NAMES, gen.MASTER}
    for case, entries in _expected()["cases"].items():
        for entry in entries:
            assert set(entry) <= {"type", "measure", "tracks", "region"}, case
            assert entry["type"] in types, case
            assert re.fullmatch(r"[a-z][a-z0-9_]*", entry["measure"]), case
            assert entry["tracks"] == sorted(entry["tracks"]), case
            assert set(entry["tracks"]) <= names, case
            if "region" in entry:
                assert entry["region"] in gen.REGIONS, case


def test_every_section_5_fault_class_is_covered() -> None:
    covered = {e["type"] for entries in _expected()["cases"].values() for e in entries}
    assert covered >= SECTION_5_TYPES


# --- snapshot.json ----------------------------------------------------------------------------


def _snapshot() -> Snapshot:
    return load_snapshot(SNAPSHOT)


def test_snapshot_validates_against_the_schema() -> None:
    assert schema_errors(SNAPSHOT_ID, json.loads(SNAPSHOT.read_text(encoding="utf-8"))) == []


def test_snapshot_tracks_are_the_generated_tracks_and_the_master() -> None:
    tracks = _snapshot().tracks
    audio = [t for t in tracks if t.kind is not TrackKind.master]
    masters = [t for t in tracks if t.kind is TrackKind.master]
    assert [t.track_ref.name for t in audio] == list(gen.TRACK_NAMES)
    assert [t.track_ref.index for t in audio] == list(range(len(gen.TRACK_NAMES)))
    assert all(t.kind is TrackKind.audio for t in audio)
    assert [t.track_ref.name for t in masters] == [gen.MASTER]
    assert tracks[-1] is masters[0]


def test_snapshot_lom_ids_are_positive_and_unique() -> None:
    ids = [t.track_ref.lom_id for t in _snapshot().tracks]
    assert all(i > 0 for i in ids)
    assert len(set(ids)) == len(ids)


def test_snapshot_devices_follow_decision_15() -> None:
    devices = {t.track_ref.name: [d.class_name for d in t.devices] for t in _snapshot().tracks}
    assert devices == {
        "Kick": ["Compressor2"],
        "Snare": ["DrumBuss"],
        "Hats": [],
        "Bass": ["Eq8"],
        "Keys": ["Eq8"],
        "Pad": ["StereoGain"],
        "Master": ["GlueCompressor", "StereoGain"],
    }
    for track in _snapshot().tracks:
        assert [d.chain_index for d in track.devices] == list(range(len(track.devices)))
        assert all(d.device_type == "builtin" for d in track.devices)


def test_snapshot_parameters_are_within_their_ranges() -> None:
    for track in _snapshot().tracks:
        mixer = [track.mixer.volume, track.mixer.pan]
        for param in [*mixer, *(p for d in track.devices for p in d.parameters)]:
            assert param.min < param.max, (track.track_ref.name, param.name)
            assert param.min <= param.value <= param.max, (track.track_ref.name, param.name)


def test_eq_eight_band_gains_span_plus_minus_15_db() -> None:
    for track in _snapshot().tracks:
        for device in (d for d in track.devices if d.class_name == "Eq8"):
            gains = [p for p in device.parameters if re.fullmatch(r"\d Gain A", p.name)]
            assert gains, track.track_ref.name
            assert all((p.min, p.max) == (-15.0, 15.0) for p in gains)


def test_match_tracks_maps_every_written_file(tmp_path: Path) -> None:
    files = gen.write_case("clean_with_reference", tmp_path)
    matched = match_tracks(files.tracks, _snapshot(), master=files.master)
    assert [t.track_ref.name for t in matched] == [*gen.TRACK_NAMES, gen.MASTER]
