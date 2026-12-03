# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SetLoopMessage(BaseModel):
    """
    Service to device. Set the arrangement loop and switch it on.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["set_loop"]
    """
    Message type.
    """
    correlation_id: UUID
    """
    Chosen by the service for each command; the device's ack or error echoes it.
    """
    start_beats: Annotated[float, Field(ge=0.0)]
    """
    Loop start in beats.
    """
    length_beats: Annotated[float, Field(gt=0.0)]
    """
    Loop length in beats.
    """
