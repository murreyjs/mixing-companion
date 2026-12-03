# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StatusMessage(BaseModel):
    """
    Service to device. Text for the device UI, such as "listening" or "report ready".
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["status"]
    """
    Message type.
    """
    correlation_id: UUID
    """
    Chosen by the service for each command; the device's ack or error echoes it.
    """
    text: Annotated[str, Field(max_length=80, min_length=1)]
    """
    Short status line.
    """
