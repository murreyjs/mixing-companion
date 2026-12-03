# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class HeartbeatMessage(BaseModel):
    """
    Probe to analyzer, in a JSON frame (PROTOCOL.md). Sent about once a second while connected.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["heartbeat"]
    """
    Message type.
    """
    armed: bool
    """
    Whether the probe is streaming.
    """
    dropped_frames: Annotated[int, Field(ge=0)]
    """
    Frames lost to ring buffer overflow since the last arm.
    """
    last_sequence: Annotated[int | None, Field(ge=0)] = None
    """
    Sequence number of the last audio frame sent. Absent before the first one.
    """
