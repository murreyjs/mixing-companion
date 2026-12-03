# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class HelloMessage(BaseModel):
    """
    Device to service. First message after the WebSocket connects.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["hello"]
    """
    Message type.
    """
    device_version: Annotated[str, Field(pattern="^\\d+\\.\\d+\\.\\d+$")]
    """
    Companion device version (semver).
    """
    live_version: str
    """
    Ableton Live version, as the Live API reports it.
    """
    max_version: str
    """
    Max version running the device.
    """
