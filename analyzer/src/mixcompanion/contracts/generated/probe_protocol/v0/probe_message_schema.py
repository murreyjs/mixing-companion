# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import Field, RootModel

from . import handshake_schema, heartbeat_schema, pong_schema


class ProbeMessage(
    RootModel[
        handshake_schema.HandshakeMessage
        | pong_schema.PongMessage
        | heartbeat_schema.HeartbeatMessage
    ]
):
    root: Annotated[
        handshake_schema.HandshakeMessage
        | pong_schema.PongMessage
        | heartbeat_schema.HeartbeatMessage,
        Field(discriminator="type", title="ProbeMessage"),
    ]
    """
    Any JSON message a probe sends to the analyzer.
    """
