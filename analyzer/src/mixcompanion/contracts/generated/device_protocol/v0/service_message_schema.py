# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import Field, RootModel

from . import (
    play_schema,
    request_snapshot_schema,
    set_loop_schema,
    status_schema,
    stop_schema,
)


class ServiceMessage(
    RootModel[
        request_snapshot_schema.RequestSnapshotMessage
        | set_loop_schema.SetLoopMessage
        | play_schema.PlayMessage
        | stop_schema.StopMessage
        | status_schema.StatusMessage
    ]
):
    root: Annotated[
        request_snapshot_schema.RequestSnapshotMessage
        | set_loop_schema.SetLoopMessage
        | play_schema.PlayMessage
        | stop_schema.StopMessage
        | status_schema.StatusMessage,
        Field(discriminator="type", title="ServiceMessage"),
    ]
    """
    Any message the service sends to the device. These five are the only commands the device accepts; it never writes to the Live set (ADR-001, ADR-004).
    """
