# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, RootModel

from ...mix_report.v0 import mix_report_schema


class Path(RootModel[str]):
    root: Annotated[str, Field(min_length=1)]


class AnalyzeFilesInput(BaseModel):
    """
    Input of the analyze_files tool (offline mode, F6).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    paths: Annotated[list[Path], Field(min_length=1)]
    """
    Audio files, one per track.
    """
    snapshot_path: Annotated[str | None, Field(min_length=1)] = None
    """
    A saved session snapshot to use for track and device names.
    """
    goal: str | None = None
    """
    The user's goal, verbatim.
    """
    master_path: Annotated[str | None, Field(min_length=1)] = None
    """
    The bounced master, measured as the master track. Added in 0.2.0.
    """
    tempo: Annotated[float | None, Field(gt=0.0)] = None
    """
    Tempo in BPM, when there's no snapshot to read it from. Added in 0.2.0.
    """
    goal_targets: list[mix_report_schema.GoalTarget] | None = None
    """
    The goal as measurable targets the user agreed to; stored in the report's meta.goal_targets. Added in 0.2.0.
    """
