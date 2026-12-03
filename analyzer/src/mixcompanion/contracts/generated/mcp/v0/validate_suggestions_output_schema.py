# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Status(StrEnum):
    """
    accepted or rejected.
    """

    accepted = "accepted"
    rejected = "rejected"


class Code(StrEnum):
    """
    Reason code.
    """

    uncited = "uncited"
    unknown_finding = "unknown_finding"
    unknown_track = "unknown_track"
    wrong_track = "wrong_track"
    device_not_found = "device_not_found"
    parameter_not_found = "parameter_not_found"
    out_of_range = "out_of_range"


class RejectReason(BaseModel):
    """
    One reason a suggestion was rejected.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    code: Code
    """
    Reason code.
    """
    message: str
    """
    Human-readable detail.
    """


class SuggestionResult(BaseModel):
    """
    Verdict on one suggestion.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    index: Annotated[int, Field(ge=0)]
    """
    Position of the suggestion in the input.
    """
    status: Status
    """
    accepted or rejected.
    """
    reasons: list[RejectReason]
    """
    Why it was rejected. Empty when accepted.
    """


class ValidateSuggestionsOutput(BaseModel):
    """
    Output of the validate_suggestions tool.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    report_id: UUID
    """
    The report the suggestions were checked against.
    """
    results: list[SuggestionResult]
    """
    One result per suggestion, in input order.
    """
