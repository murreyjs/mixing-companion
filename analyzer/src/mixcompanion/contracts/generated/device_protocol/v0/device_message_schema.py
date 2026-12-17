# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import Field, RootModel

from . import (
    ack_schema,
    diagnostic_schema,
    error_schema,
    hello_schema,
    probe_map_schema,
    snapshot_patch_schema,
    snapshot_schema,
    transport_state_schema,
)


class DeviceMessage(
    RootModel[
        hello_schema.HelloMessage
        | snapshot_schema.SnapshotMessage
        | snapshot_patch_schema.SnapshotPatchMessage
        | transport_state_schema.TransportStateMessage
        | probe_map_schema.ProbeMapMessage
        | ack_schema.AckMessage
        | error_schema.ErrorMessage
        | diagnostic_schema.DiagnosticMessage
    ]
):
    root: Annotated[
        hello_schema.HelloMessage
        | snapshot_schema.SnapshotMessage
        | snapshot_patch_schema.SnapshotPatchMessage
        | transport_state_schema.TransportStateMessage
        | probe_map_schema.ProbeMapMessage
        | ack_schema.AckMessage
        | error_schema.ErrorMessage
        | diagnostic_schema.DiagnosticMessage,
        Field(discriminator="type", title="DeviceMessage"),
    ]
    """
    Any message the device sends to the service.
    """
