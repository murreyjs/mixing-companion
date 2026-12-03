# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class RemeasureInput(BaseModel):
    """
    Input of the remeasure tool: measure the same section again.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    report_id: UUID
    """
    A report id from an earlier listen, remeasure or analyze_files.
    """
