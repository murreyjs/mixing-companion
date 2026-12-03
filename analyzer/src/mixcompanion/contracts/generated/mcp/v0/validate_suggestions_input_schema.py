# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, RootModel


class FindingId(RootModel[str]):
    root: Annotated[str, Field(pattern="^f[0-9]+$")]


class Suggestion(BaseModel):
    """
    One suggested change.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    finding_ids: Annotated[list[FindingId], Field(min_length=1)]
    """
    Findings the suggestion addresses.
    """
    track: Annotated[str, Field(min_length=1)]
    """
    Track name.
    """
    device: Annotated[str, Field(min_length=1)]
    """
    Device display name on that track.
    """
    parameter: Annotated[str | None, Field(min_length=1)] = None
    """
    Parameter name, when the change is to one parameter.
    """
    change: Annotated[str, Field(min_length=1)]
    """
    The change, in words and numbers.
    """
    rationale: Annotated[str, Field(min_length=1)]
    """
    Why, in terms of the cited findings.
    """


class ValidateSuggestionsInput(BaseModel):
    """
    Input of the validate_suggestions tool (ADR-002).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    report_id: UUID
    """
    A report id from an earlier listen, remeasure or analyze_files.
    """
    suggestions: Annotated[list[Suggestion], Field(min_length=1)]
    """
    Suggestions to check, in the order they'll be shown.
    """
