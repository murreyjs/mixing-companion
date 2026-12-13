"""The snapshot hash: canonical JSON hashed with SHA-256 (F4 plan Phase 7, goals.md Decision 12)."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

import pytest

from mixcompanion.session.hashing import canonical_json, snapshot_hash
from mixcompanion.session.offline import load_snapshot, snapshot_json, synthetic_snapshot
from tests.schemas import REPO_ROOT

FULL_FIXTURE = REPO_ROOT / "schemas/fixtures/valid/snapshot/v0/snapshot/full.json"
FILES = [Path("Kick.wav"), Path("Bass.wav")]


def test_canonical_json_sorts_keys_drops_whitespace_and_keeps_unicode() -> None:
    assert canonical_json({"b": [1, "é"], "a": {"d": True, "c": None}}) == (
        '{"a":{"c":null,"d":true},"b":[1,"é"]}'
    )


def test_canonical_json_writes_integral_floats_as_integers() -> None:
    # RFC 8785 (JavaScript number form), so the companion (F7) hashes 120.0 the same as 120.
    assert canonical_json({"tempo": 120.0, "pan": -0.0, "volume": 0.85}) == (
        '{"pan":0,"tempo":120,"volume":0.85}'
    )


def test_canonical_json_refuses_nan() -> None:
    with pytest.raises(ValueError):
        canonical_json({"value": math.nan})


def test_hash_is_sha256_of_the_canonical_json() -> None:
    snapshot = synthetic_snapshot(FILES, length_seconds=2.0)
    digest = hashlib.sha256(
        canonical_json(snapshot.model_dump(mode="json", exclude_none=True)).encode()
    ).hexdigest()
    assert snapshot_hash(snapshot) == f"sha256:{digest}"
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", snapshot_hash(snapshot))


def test_hash_is_stable_for_the_same_snapshot() -> None:
    a = synthetic_snapshot(FILES, length_seconds=2.0)
    b = synthetic_snapshot(FILES, length_seconds=2.0)
    assert snapshot_hash(a) == snapshot_hash(b)


def test_one_field_change_changes_the_hash() -> None:
    snapshot = synthetic_snapshot(FILES, length_seconds=2.0)
    track = snapshot.tracks[1]
    muted = track.model_copy(update={"mixer": track.mixer.model_copy(update={"mute": True})})
    changed = snapshot.model_copy(update={"tracks": [snapshot.tracks[0], muted]})
    assert snapshot_hash(changed) != snapshot_hash(snapshot)


def test_hash_survives_a_round_trip_through_the_written_file(tmp_path: Path) -> None:
    for snapshot in (synthetic_snapshot(FILES, length_seconds=2.0), load_snapshot(FULL_FIXTURE)):
        path = tmp_path / "snapshot.json"
        path.write_text(snapshot_json(snapshot), encoding="utf-8")
        assert snapshot_hash(load_snapshot(path)) == snapshot_hash(snapshot)
