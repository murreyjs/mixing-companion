# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class PongMessage(BaseModel):
    """
    Probe to analyzer, in a JSON frame (PROTOCOL.md). Answer to ping.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["pong"]
    """
    Message type.
    """
    nonce: Annotated[int, Field(ge=0)]
    """
    The ping's nonce.
    """
