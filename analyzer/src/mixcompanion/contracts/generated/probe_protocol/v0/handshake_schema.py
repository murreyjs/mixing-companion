# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Os(StrEnum):
    """
    Operating system.
    """

    macos = "macos"
    windows = "windows"


class Format(StrEnum):
    """
    Plug-in format.
    """

    vst3 = "vst3"
    au = "au"


class SupportedMode(StrEnum):
    raw = "raw"
    features = "features"


class HandshakeMessage(BaseModel):
    """
    Probe to analyzer, in a JSON frame (PROTOCOL.md). First frame after the probe connects.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["handshake"]
    """
    Message type.
    """
    protocol_version: Annotated[int, Field(ge=1)]
    """
    Frame layout version the probe speaks (PROTOCOL.md `version`).
    """
    probe_instance_id: UUID
    """
    UUID made when the plug-in is instantiated and saved in its state.
    """
    plugin_version: Annotated[str, Field(pattern="^\\d+\\.\\d+\\.\\d+$")]
    """
    Probe version (semver).
    """
    os: Os
    """
    Operating system.
    """
    format: Format
    """
    Plug-in format.
    """
    host: str
    """
    Host name and version, as the plug-in sees it.
    """
    sample_rate: Annotated[float, Field(gt=0.0)]
    """
    Sample rate in Hz.
    """
    channel_count: Annotated[int, Field(ge=1, le=32)]
    """
    Channels the probe will send.
    """
    max_block_size: Annotated[int, Field(ge=1)]
    """
    Largest host block, in samples per channel.
    """
    supported_modes: Annotated[list[SupportedMode], Field(min_length=1)]
    """
    Capture modes the probe supports.
    """
    probe_tag: Annotated[int | None, Field(ge=0, le=1048575)] = None
    """
    The UUID's last 20 bits, as the probe's Probe ID parameter shows it (added in 0.2.0). The companion reads the parameter through the Live API to match probes to tracks.
    """
