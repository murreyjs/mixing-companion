# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReassignIdMessage(BaseModel):
    """
    Analyzer to probe, in a JSON frame (PROTOCOL.md). Added in 0.2.0. The probe makes a new instance UUID and tag, saves them in its state and sends a fresh handshake. Sent to the second probe that connects with a UUID already in use, as happens when a probe is duplicated.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["reassign_id"]
    """
    Message type.
    """
