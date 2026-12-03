# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel


class AddOperation(BaseModel):
    """
    RFC 6902 add operation.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    op: Literal["add"]
    """
    Operation.
    """
    path: Annotated[str, Field(pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) into the snapshot.
    """
    value: Any
    """
    Any JSON value.
    """


class RemoveOperation(BaseModel):
    """
    RFC 6902 remove operation.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    op: Literal["remove"]
    """
    Operation.
    """
    path: Annotated[str, Field(pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) into the snapshot.
    """


class ReplaceOperation(BaseModel):
    """
    RFC 6902 replace operation.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    op: Literal["replace"]
    """
    Operation.
    """
    path: Annotated[str, Field(pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) into the snapshot.
    """
    value: Any
    """
    Any JSON value.
    """


class MoveOperation(BaseModel):
    """
    RFC 6902 move operation.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    op: Literal["move"]
    """
    Operation.
    """
    path: Annotated[str, Field(pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) into the snapshot.
    """
    from_: Annotated[str, Field(alias="from", pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) to the source location.
    """


class CopyOperation(BaseModel):
    """
    RFC 6902 copy operation.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    op: Literal["copy"]
    """
    Operation.
    """
    path: Annotated[str, Field(pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) into the snapshot.
    """
    from_: Annotated[str, Field(alias="from", pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) to the source location.
    """


class TestOperation(BaseModel):
    """
    RFC 6902 test operation.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    op: Literal["test"]
    """
    Operation.
    """
    path: Annotated[str, Field(pattern="^(/([^~/]|~[01])*)*$")]
    """
    JSON Pointer (RFC 6901) into the snapshot.
    """
    value: Any
    """
    Any JSON value.
    """


class JsonPatchOperation(
    RootModel[
        AddOperation
        | RemoveOperation
        | ReplaceOperation
        | MoveOperation
        | CopyOperation
        | TestOperation
    ]
):
    root: Annotated[
        AddOperation
        | RemoveOperation
        | ReplaceOperation
        | MoveOperation
        | CopyOperation
        | TestOperation,
        Field(discriminator="op"),
    ]
    """
    One operation, selected by op.
    """


class JsonPatch(RootModel[list[JsonPatchOperation]]):
    """
    An RFC 6902 JSON Patch: a list of operations applied in order.
    """

    root: Annotated[list[JsonPatchOperation], Field(title="JsonPatch")]
    """
    An RFC 6902 JSON Patch: a list of operations applied in order.
    """
