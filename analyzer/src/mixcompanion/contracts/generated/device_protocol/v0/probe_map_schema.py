# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ...snapshot.v0 import track_ref_schema


class Entry(BaseModel):
    """
    One probe and its track.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    probe_instance_id: UUID
    """
    The probe's instance UUID (§4.2 handshake).
    """
    track_ref: track_ref_schema.TrackRef


class ProbeMapMessage(BaseModel):
    """
    Device to service. Which track each probe sits on, read from each probe's instance-id parameter (§6 question 1).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["probe_map"]
    """
    Message type.
    """
    entries: list[Entry]
    """
    One entry per probe found in the set.
    """
