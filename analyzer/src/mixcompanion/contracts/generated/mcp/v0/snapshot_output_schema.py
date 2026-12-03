# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel

from ...snapshot.v0 import snapshot_schema, track_ref_schema


class TrackSummary(BaseModel):
    """
    A track and its device names.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    track_ref: track_ref_schema.TrackRef
    kind: snapshot_schema.TrackKind
    devices: list[str]
    """
    Device display names in chain order.
    """


class SessionSummary(BaseModel):
    """
    The set at a glance.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    tempo: Annotated[float, Field(gt=0.0)]
    """
    Tempo in BPM.
    """
    time_signature: snapshot_schema.TimeSignature
    loop: snapshot_schema.Loop
    tracks: list[TrackSummary]
    """
    Every track.
    """


class SnapshotSummaryOutput(BaseModel):
    """
    Summary output.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    detail: Literal["summary"]
    """
    Output detail.
    """
    summary: SessionSummary


class FullSnapshotOutput(BaseModel):
    """
    Full output.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    detail: Literal["full"]
    """
    Output detail.
    """
    snapshot: snapshot_schema.Snapshot


class SnapshotOutput(RootModel[SnapshotSummaryOutput | FullSnapshotOutput]):
    root: Annotated[
        SnapshotSummaryOutput | FullSnapshotOutput,
        Field(discriminator="detail", title="SnapshotOutput"),
    ]
    """
    Output of the snapshot tool: a summary, or the full snapshot.
    """
