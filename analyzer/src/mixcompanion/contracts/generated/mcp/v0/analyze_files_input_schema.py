# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, RootModel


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
