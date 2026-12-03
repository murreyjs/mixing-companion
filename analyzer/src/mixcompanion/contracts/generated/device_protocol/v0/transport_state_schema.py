# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ...snapshot.v0 import snapshot_schema


class TransportStateMessage(BaseModel):
    """
    Device to service. Transport state, sent when it changes.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["transport_state"]
    """
    Message type.
    """
    is_playing: bool
    """
    True while Live's transport is running.
    """
    song_time_beats: Annotated[float, Field(ge=0.0)]
    """
    Current song position in beats.
    """
    loop: snapshot_schema.Loop
