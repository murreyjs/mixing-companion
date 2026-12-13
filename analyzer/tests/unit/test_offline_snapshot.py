"""The offline track convention: synthetic snapshots and matching files to a real one (F4 plan
Phase 7, goals.md Decision 11)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import (
    Snapshot,
    TrackKind,
)
from mixcompanion.session.offline import (
    DEFAULT_TEMPO,
    MASTER_LOM_ID,
    OfflineError,
    load_snapshot,
    match_tracks,
    snapshot_json,
    synthetic_snapshot,
)
from tests.schemas import REPO_ROOT, SNAPSHOT_ID, schema_errors

FULL_FIXTURE = REPO_ROOT / "schemas/fixtures/valid/snapshot/v0/snapshot/full.json"
FILES = [Path("stems/Kick.wav"), Path("other/Bass DI.aiff"), Path("Vox.flac")]


def _snapshot_with(*names: str, master: str = "Master") -> Snapshot:
    """A real-looking snapshot: audio tracks with positive lom ids, then the master track."""
    base = synthetic_snapshot(FILES[:1], master=Path("mix.wav"), length_seconds=2.0)
    template, master_template = base.tracks[0], base.tracks[-1]
    tracks = [
        template.model_copy(
            update={
                "track_ref": template.track_ref.model_copy(
                    update={"lom_id": 10 + i, "index": i, "name": n}
                )
            }
        )
        for i, n in enumerate(names)
    ]
    tracks.append(
        master_template.model_copy(
            update={
                "track_ref": master_template.track_ref.model_copy(
                    update={"lom_id": 3, "name": master}
                )
            }
        )
    )
    return base.model_copy(update={"tracks": tracks})


# --- synthetic snapshot ----------------------------------------------------------------------


def test_synthetic_tracks_follow_argument_order_with_negative_lom_ids() -> None:
    snapshot = synthetic_snapshot(FILES, length_seconds=2.0)
    refs = [t.track_ref for t in snapshot.tracks]
    assert [r.name for r in refs] == ["Kick", "Bass DI", "Vox"]
    assert [r.index for r in refs] == [0, 1, 2]
    assert [r.lom_id for r in refs] == [-1, -2, -3]
    assert all(t.kind is TrackKind.audio for t in snapshot.tracks)


def test_synthetic_tracks_have_unity_mixer_no_sends_or_devices_and_go_to_master() -> None:
    track = synthetic_snapshot(FILES[:1], length_seconds=2.0).tracks[0]
    volume, pan = track.mixer.volume, track.mixer.pan
    assert (volume.value, volume.display, volume.min, volume.max) == (0.85, "0.0 dB", 0.0, 1.0)
    assert (pan.value, pan.display, pan.min, pan.max) == (0.0, "C", -1.0, 1.0)
    assert not volume.is_quantized and not pan.is_quantized
    assert not track.mixer.mute and not track.mixer.solo
    assert track.sends == [] and track.devices == []
    assert track.group_parent is None
    assert track.output_routing.type == "Master"


def test_synthetic_set_has_the_tempo_four_four_and_the_loop_off_over_the_section() -> None:
    snapshot = synthetic_snapshot(FILES, tempo=90.0, length_seconds=4.0)
    assert snapshot.set.tempo == 90.0
    assert (
        snapshot.set.time_signature.numerator,
        int(snapshot.set.time_signature.denominator),
    ) == (4, 4)
    loop = snapshot.set.loop
    assert not loop.enabled
    assert loop.start_beats == 0.0
    assert loop.length_beats == pytest.approx(6.0)  # 4 s at 90 BPM


def test_synthetic_default_tempo_is_lives_default() -> None:
    assert DEFAULT_TEMPO == 120.0
    assert synthetic_snapshot(FILES, length_seconds=1.0).set.tempo == 120.0


def test_master_file_becomes_the_master_track_after_the_audio_tracks() -> None:
    snapshot = synthetic_snapshot(FILES[:2], master=Path("bounce/Mix.wav"), length_seconds=2.0)
    master = snapshot.tracks[-1]
    assert master.kind is TrackKind.master
    assert (master.track_ref.lom_id, master.track_ref.index, master.track_ref.name) == (
        MASTER_LOM_ID,
        0,
        "Mix",
    )
    assert MASTER_LOM_ID == -1000
    assert master.sends == [] and master.devices == []
    assert [t.track_ref.index for t in snapshot.tracks[:-1]] == [0, 1]


def test_synthetic_snapshot_validates_against_the_schema() -> None:
    snapshot = synthetic_snapshot(FILES, master=Path("mix.wav"), tempo=128.0, length_seconds=3.5)
    data = json.loads(snapshot_json(snapshot))
    assert schema_errors(SNAPSHOT_ID, data) == []
    assert "group_parent" not in data["tracks"][0]


def test_synthetic_snapshot_needs_files_and_a_positive_length() -> None:
    with pytest.raises(OfflineError):
        synthetic_snapshot([], length_seconds=1.0)
    with pytest.raises(OfflineError):
        synthetic_snapshot(FILES, length_seconds=0.0)


# --- loading and matching a real snapshot ----------------------------------------------------


def test_load_snapshot_reads_a_valid_snapshot(tmp_path: Path) -> None:
    snapshot = load_snapshot(FULL_FIXTURE)
    assert snapshot.set.tempo == 124.5
    path = tmp_path / "s.json"
    path.write_text(snapshot_json(snapshot), encoding="utf-8")
    assert load_snapshot(path) == snapshot


@pytest.mark.parametrize("content", ["not json", '{"schema_version": "0.1.0"}'])
def test_load_snapshot_rejects_bad_files(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(OfflineError, match=r"bad\.json"):
        load_snapshot(path)


def test_load_snapshot_rejects_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(OfflineError, match=r"missing\.json"):
        load_snapshot(tmp_path / "missing.json")


def test_files_match_tracks_by_exact_name_in_argument_order() -> None:
    snapshot = _snapshot_with("Vox", "Kick", "Bass DI")
    matched = match_tracks(FILES, snapshot)
    assert [t.track_ref.name for t in matched] == ["Kick", "Bass DI", "Vox"]
    assert [t.track_ref.lom_id for t in matched] == [11, 12, 10]


def test_exact_case_wins_over_a_case_insensitive_match() -> None:
    snapshot = _snapshot_with("kick", "Kick")
    assert match_tracks([Path("Kick.wav")], snapshot)[0].track_ref.lom_id == 11


def test_case_insensitive_match_is_the_fallback() -> None:
    snapshot = _snapshot_with("KICK")
    assert match_tracks([Path("kick.wav")], snapshot)[0].track_ref.name == "KICK"


def test_unmatched_file_is_an_error_listing_the_track_names() -> None:
    snapshot = _snapshot_with("Kick", "Snare")
    with pytest.raises(OfflineError, match="Hat") as error:
        match_tracks([Path("Hat.wav")], snapshot)
    assert all(name in str(error.value) for name in ("Kick", "Snare", "Master"))


@pytest.mark.parametrize(
    ("names", "file"), [(("Kick", "Kick"), "Kick"), (("KICK", "kick"), "Kick")]
)
def test_ambiguous_match_is_an_error(names: tuple[str, ...], file: str) -> None:
    snapshot = _snapshot_with(*names)
    with pytest.raises(OfflineError, match="more than one"):
        match_tracks([Path(f"{file}.wav")], snapshot)


def test_two_files_matching_one_track_is_an_error() -> None:
    snapshot = _snapshot_with("Kick")
    with pytest.raises(OfflineError, match="Kick"):
        match_tracks([Path("a/Kick.wav"), Path("b/kick.wav")], snapshot)


def test_master_file_matches_the_master_track_whatever_its_name() -> None:
    snapshot = _snapshot_with("Kick", master="Main")
    matched = match_tracks([Path("Kick.wav")], snapshot, master=Path("bounce.wav"))
    assert [t.kind for t in matched] == [TrackKind.audio, TrackKind.master]
    assert matched[-1].track_ref.name == "Main"


def test_master_file_without_a_master_track_is_an_error() -> None:
    snapshot = _snapshot_with("Kick")
    snapshot = snapshot.model_copy(update={"tracks": snapshot.tracks[:-1]})
    with pytest.raises(OfflineError, match="master"):
        match_tracks([Path("Kick.wav")], snapshot, master=Path("mix.wav"))
