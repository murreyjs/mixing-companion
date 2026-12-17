# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Severity(StrEnum):
    """
    info: worth knowing, nothing is wrong yet. warn: a limit the design relies on was broken.
    """

    info = "info"
    warn = "warn"


class DiagnosticMessage(BaseModel):
    """
    Device to service. An assumption check failed; the device carries on. Sent the first time a code fires, then at most once a minute with the updated count. Added in 0.2.0.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["diagnostic"]
    """
    Message type.
    """
    code: Annotated[str, Field(pattern="^D[0-9]+\\.[a-z0-9_]+$")]
    """
    Check code: D, the decision's number, a dot and a name, such as "D8.snapshot_large".
    """
    decision: Annotated[int, Field(ge=1)]
    """
    Number of the design decision the check guards.
    """
    severity: Severity
    """
    info: worth knowing, nothing is wrong yet. warn: a limit the design relies on was broken.
    """
    observed: float | str
    """
    What the device saw, such as a size in bytes or a class name.
    """
    limit: float | str
    """
    The limit or expected value the check compares against.
    """
    detail: str | None = None
    """
    Where it happened or other context, in plain text.
    """
    count: Annotated[int, Field(ge=1)]
    """
    How many times the code has fired this session.
    """
    first_seen: AwareDatetime
    """
    When the code first fired this session, in UTC to the second.
    """
    last_seen: AwareDatetime
    """
    When the code last fired, in UTC to the second.
    """
