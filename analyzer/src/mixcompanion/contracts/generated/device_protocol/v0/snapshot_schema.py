# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ...snapshot.v0 import snapshot_schema


class SnapshotMessage(BaseModel):
    """
    Device to service. A full session snapshot.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["snapshot"]
    """
    Message type.
    """
    correlation_id: UUID | None = None
    """
    Set when this answers request_snapshot; absent when the device sends it on its own.
    """
    revision: Annotated[int, Field(ge=0)]
    """
    Snapshot revision. Each snapshot_patch moves it up by one.
    """
    snapshot: snapshot_schema.Snapshot
