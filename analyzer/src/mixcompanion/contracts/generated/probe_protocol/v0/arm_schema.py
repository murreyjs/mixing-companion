# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Mode(StrEnum):
    """
    raw: audio frames. features: feature frames (F11).
    """

    raw = "raw"
    features = "features"


class ArmMessage(BaseModel):
    """
    Analyzer to probe, in a JSON frame (PROTOCOL.md). Start streaming. Probes send audio or feature frames only while armed.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["arm"]
    """
    Message type.
    """
    mode: Mode
    """
    raw: audio frames. features: feature frames (F11).
    """
    feature_schema_id: Annotated[str | None, Field(min_length=1)] = None
    """
    Feature vector schema, required in features mode (F11).
    """
