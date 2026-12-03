# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RequestSnapshotMessage(BaseModel):
    """
    Service to device. Ask for a full snapshot. The device answers with a snapshot message carrying the same correlation_id.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["request_snapshot"]
    """
    Message type.
    """
    correlation_id: UUID
    """
    Chosen by the service for each command; the device's ack or error echoes it.
    """
