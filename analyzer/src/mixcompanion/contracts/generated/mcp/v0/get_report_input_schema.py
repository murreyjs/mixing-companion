# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class Detail(StrEnum):
    """
    summary (default) or full.
    """

    summary = "summary"
    full = "full"


class GetReportInput(BaseModel):
    """
    Input of the get_report tool.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    report_id: UUID
    """
    A report id from an earlier listen, remeasure or analyze_files.
    """
    detail: Detail | None = None
    """
    summary (default) or full.
    """
