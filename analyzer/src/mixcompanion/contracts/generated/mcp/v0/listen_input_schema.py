# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel


class Track(RootModel[str]):
    root: Annotated[str, Field(min_length=1)]


class CurrentLoopSection(BaseModel):
    """
    The loop as set in Live.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["current_loop"]
    """
    Section kind.
    """


class BarsSection(BaseModel):
    """
    A bar range.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["bars"]
    """
    Section kind.
    """
    start_bar: Annotated[int, Field(ge=1)]
    """
    First bar, from 1.
    """
    length_bars: Annotated[int, Field(ge=1)]
    """
    Number of bars.
    """


class SectionRequest(RootModel[CurrentLoopSection | BarsSection]):
    root: Annotated[CurrentLoopSection | BarsSection, Field(discriminator="kind")]
    """
    What to play. Defaults to the current loop.
    """


class ListenInput(BaseModel):
    """
    Input of the listen tool: capture a section, measure it, return a mix report.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    section: SectionRequest | None = None
    tracks: Annotated[list[Track] | None, Field(min_length=1)] = None
    """
    Track names to measure. Leave out to measure every probed track.
    """
    goal: str | None = None
    """
    The user's goal, verbatim.
    """
