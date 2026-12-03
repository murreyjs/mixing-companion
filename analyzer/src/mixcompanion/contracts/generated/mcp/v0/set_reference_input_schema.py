# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Section(BaseModel):
    """
    Part of the file to use. Defaults to the whole file.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    start_seconds: Annotated[float, Field(ge=0.0)]
    """
    Start in seconds.
    """
    end_seconds: Annotated[float, Field(gt=0.0)]
    """
    End in seconds.
    """


class SetReferenceInput(BaseModel):
    """
    Input of the set_reference tool.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    path: Annotated[str, Field(min_length=1)]
    """
    Reference audio file path.
    """
    section: Section | None = None
    """
    Part of the file to use. Defaults to the whole file.
    """
