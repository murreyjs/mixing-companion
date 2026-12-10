# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import Field, RootModel

from . import arm_schema, disarm_schema, ping_schema, reassign_id_schema


class AnalyzerMessage(
    RootModel[
        arm_schema.ArmMessage
        | disarm_schema.DisarmMessage
        | ping_schema.PingMessage
        | reassign_id_schema.ReassignIdMessage
    ]
):
    root: Annotated[
        arm_schema.ArmMessage
        | disarm_schema.DisarmMessage
        | ping_schema.PingMessage
        | reassign_id_schema.ReassignIdMessage,
        Field(discriminator="type", title="AnalyzerMessage"),
    ]
    """
    Any JSON message the analyzer sends to a probe. The probe accepts nothing else.
    """
