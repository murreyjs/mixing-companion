"""The offline track convention: which snapshot tracks a set of audio files stands for (F4
goals.md Decision 11). F6's `analyze_files` reuses it.

Without a snapshot, `synthetic_snapshot` makes one `audio` track per file, in argument order:
index = position, name = file stem, `lom_id = -(index + 1)` (negative, so it can't collide with
a real LOM id), mixer at unity gain and center pan, no sends or devices, output to Master. A
`master` file becomes the master track (index 0, `lom_id` -1000), listed last as in Live. The set
has the given tempo, 4/4, and the loop off over the section.

With a real snapshot, `match_tracks` matches each file to the track whose name equals its stem,
case-sensitively first and then case-insensitively. No match, more than one match, or two files
on one track is an error. A `master` file matches the snapshot's master track whatever its name.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import ValidationError

from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import (
    Denominator,
    Loop,
    Mixer,
    OutputRouting,
    Parameter,
    SetInfo,
    Snapshot,
    TimeSignature,
    Track,
    TrackKind,
)
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef

SNAPSHOT_SCHEMA_VERSION = "0.1.0"
DEFAULT_TEMPO = 120.0
"""Live's default tempo, in BPM."""
MASTER_LOM_ID = -1000
UNITY_VOLUME = 0.85
"""Live's raw mixer volume value for 0.0 dB."""


class OfflineError(ValueError):
    """The files can't be tied to snapshot tracks. The message says which file and why."""


def _mixer(prefix: str, pan_name: str) -> Mixer:
    return Mixer(
        volume=Parameter(
            name=f"{prefix} Volume",
            value=UNITY_VOLUME,
            display="0.0 dB",
            min=0.0,
            max=1.0,
            is_quantized=False,
        ),
        pan=Parameter(name=pan_name, value=0.0, display="C", min=-1.0, max=1.0, is_quantized=False),
        mute=False,
        solo=False,
    )


def _track(ref: TrackRef, kind: TrackKind) -> Track:
    master = kind is TrackKind.master
    return Track(
        track_ref=ref,
        kind=kind,
        output_routing=OutputRouting(type="Ext. Out", channel="1/2")
        if master
        else OutputRouting(type="Master", channel="Track In"),
        mixer=_mixer("Master", "Master Pan") if master else _mixer("Track", "Track Panning"),
        sends=[],
        devices=[],
    )


def synthetic_snapshot(
    paths: Sequence[Path],
    *,
    master: Path | None = None,
    tempo: float = DEFAULT_TEMPO,
    length_seconds: float,
) -> Snapshot:
    """A snapshot standing for `paths` (and `master`) when there is no Live session."""
    if not paths:
        raise OfflineError("no files to analyze")
    if length_seconds <= 0:
        raise OfflineError(f"the section must be longer than 0 s (got {length_seconds} s)")
    tracks = [
        _track(TrackRef(lom_id=-(i + 1), index=i, name=p.stem), TrackKind.audio)
        for i, p in enumerate(paths)
    ]
    if master is not None:
        tracks.append(
            _track(TrackRef(lom_id=MASTER_LOM_ID, index=0, name=master.stem), TrackKind.master)
        )
    return Snapshot(
        schema_version=SNAPSHOT_SCHEMA_VERSION,
        set=SetInfo(
            tempo=tempo,
            time_signature=TimeSignature(numerator=4, denominator=Denominator.integer_4),
            loop=Loop(enabled=False, start_beats=0.0, length_beats=length_seconds * tempo / 60.0),
        ),
        tracks=tracks,
    )


def load_snapshot(path: Path) -> Snapshot:
    """Reads and validates a snapshot file."""
    try:
        return Snapshot.model_validate_json(path.read_bytes())
    except OSError as error:
        raise OfflineError(f"{path}: can't read snapshot ({error.strerror})") from error
    except ValidationError as error:
        raise OfflineError(f"{path}: not a valid snapshot\n{error}") from error


def snapshot_json(snapshot: Snapshot) -> str:
    """The snapshot as indented JSON. The schema has no nullable fields, so None means absent."""
    return snapshot.model_dump_json(indent=2, exclude_none=True) + "\n"


def _names(snapshot: Snapshot) -> str:
    return ", ".join(repr(t.track_ref.name) for t in snapshot.tracks)


def _match_one(path: Path, snapshot: Snapshot) -> Track:
    stem = path.stem
    same: list[Callable[[str], bool]] = [
        lambda name: name == stem,
        lambda name: name.casefold() == stem.casefold(),
    ]
    for matches in same:
        found = [t for t in snapshot.tracks if matches(t.track_ref.name)]
        if len(found) > 1:
            raise OfflineError(
                f"{path}: more than one snapshot track is named {stem!r}; "
                f"tracks: {_names(snapshot)}"
            )
        if found:
            return found[0]
    raise OfflineError(f"{path}: no snapshot track is named {stem!r}; tracks: {_names(snapshot)}")


def match_tracks(
    paths: Sequence[Path], snapshot: Snapshot, *, master: Path | None = None
) -> list[Track]:
    """The snapshot track of each file, in argument order, then the master file's track."""
    files = list(paths)
    matched = [_match_one(p, snapshot) for p in files]
    if master is not None:
        masters = [t for t in snapshot.tracks if t.kind is TrackKind.master]
        if len(masters) != 1:
            raise OfflineError(f"{master}: the snapshot has {len(masters)} master tracks, not 1")
        files.append(master)
        matched.append(masters[0])
    used: dict[int, Path] = {}
    for path, track in zip(files, matched, strict=True):
        other = used.setdefault(track.track_ref.lom_id, path)
        if other is not path:
            raise OfflineError(
                f"{other} and {path} both match snapshot track {track.track_ref.name!r}"
            )
    return matched
