# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Detail(StrEnum):
    """
    summary (default) or full.
    """

    summary = "summary"
    full = "full"


class SnapshotInput(BaseModel):
    """
    Input of the snapshot tool.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    detail: Detail | None = None
    """
    summary (default) or full.
    """
