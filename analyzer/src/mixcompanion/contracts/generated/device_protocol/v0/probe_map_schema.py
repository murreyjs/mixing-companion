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
    probe_tag: Annotated[int | None, Field(ge=0, le=1048575)] = None
    """
    The probe's 20-bit tag, read from its Probe ID parameter. Added in 0.2.0.
    """
    probe_instance_id: UUID | None = None
    """
    The probe's instance UUID (§4.2 handshake). Optional since 0.2.0: an entry needs this or probe_tag.
    """
    track_ref: track_ref_schema.TrackRef
    chain_index: Annotated[int | None, Field(ge=0)] = None
    """
    The probe's position in its track's device chain, from 0. Added in 0.2.0.
    """
    latency_offset_samples: Annotated[int | None, Field(ge=0)] = None
    """
    Sum of latency_in_samples over the devices before the probe on its track. Added in 0.2.0.
    """


class ProbeMapMessage(BaseModel):
    """
    Device to service. Which track each probe sits on, found by its Probe ID parameter (§6 question 1), and the probe's latency offset. The device reads the tag, not the UUID; the service joins the two.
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
