# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class TrackRef(BaseModel):
    """
    Identifies a track in the Live set. LOM ids don't survive reloading the set, so index and name are carried too (docs/IMPLEMENTATION.md §4.3).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    lom_id: int
    """
    The track's Live Object Model id in the current session.
    """
    index: Annotated[int, Field(ge=0)]
    """
    Position in its list: song.tracks for audio, MIDI and group tracks, song.return_tracks for returns, and 0 for the master track.
    """
    name: str
    """
    Track name as shown in Live.
    """
