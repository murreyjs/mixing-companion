# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from . import json_patch_schema


class SnapshotPatchMessage(BaseModel):
    """
    Device to service. Changes since the snapshot at base_revision. If the service's revision differs from base_revision, it sends request_snapshot.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    type: Literal["snapshot_patch"]
    """
    Message type.
    """
    base_revision: Annotated[int, Field(ge=0)]
    """
    Revision the patch applies to.
    """
    revision: Annotated[int, Field(ge=0)]
    """
    Revision after the patch is applied.
    """
    operations: json_patch_schema.JsonPatch
