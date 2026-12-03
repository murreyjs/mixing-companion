# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class PingMessage(BaseModel):
    """
    Analyzer to probe, in a JSON frame (PROTOCOL.md). Liveness check.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["ping"]
    """
    Message type.
    """
    nonce: Annotated[int, Field(ge=0)]
    """
    Chosen by the analyzer; pong echoes it.
    """
