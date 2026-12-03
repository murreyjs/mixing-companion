# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Code(StrEnum):
    """
    unknown_command: not in the allowed list. invalid_message: failed schema validation. live_api_error: the Live API call failed.
    """

    unknown_command = "unknown_command"
    invalid_message = "invalid_message"
    live_api_error = "live_api_error"


class ErrorMessage(BaseModel):
    """
    Device to service. A command or message failed.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["error"]
    """
    Message type.
    """
    correlation_id: UUID
    """
    The correlation_id of the command this answers.
    """
    code: Code
    """
    unknown_command: not in the allowed list. invalid_message: failed schema validation. live_api_error: the Live API call failed.
    """
    message: str
    """
    Human-readable detail.
    """
