# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from enum import IntEnum, StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from . import track_ref_schema


class Denominator(IntEnum):
    """
    Note value of one beat. Live allows 1, 2, 4, 8 and 16.
    """

    integer_1 = 1
    integer_2 = 2
    integer_4 = 4
    integer_8 = 8
    integer_16 = 16


class TimeSignature(BaseModel):
    """
    The set's time signature.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    numerator: Annotated[int, Field(ge=1, le=99)]
    """
    Beats per bar.
    """
    denominator: Denominator
    """
    Note value of one beat. Live allows 1, 2, 4, 8 and 16.
    """


class Loop(BaseModel):
    """
    The arrangement loop.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    enabled: bool
    """
    Whether the loop switch is on.
    """
    start_beats: Annotated[float, Field(ge=0.0)]
    """
    Loop start in beats from the start of the arrangement.
    """
    length_beats: Annotated[float, Field(gt=0.0)]
    """
    Loop length in beats.
    """


class TrackKind(StrEnum):
    """
    Track type.
    """

    audio = "audio"
    midi = "midi"
    group = "group"
    return_ = "return"
    master = "master"


class OutputRouting(BaseModel):
    """
    Where the track's output goes, as Live displays it.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    type: str
    """
    Display name of the output routing type, such as "Master" or a group track's name.
    """
    channel: str
    """
    Display name of the output routing channel, such as "Track In".
    """


class DeviceType(StrEnum):
    """
    Built-in Live device, Max for Live device, or plug-in and its format. Live 11's API doesn't tell VST2 from VST3, so the companion reports every PluginDevice as vst3.
    """

    builtin = "builtin"
    max_for_live = "max_for_live"
    vst2 = "vst2"
    vst3 = "vst3"
    au = "au"


class Parameter(BaseModel):
    """
    One device or mixer parameter as the Live API reports it.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    name: str
    """
    Parameter name.
    """
    value: float
    """
    Raw value, between min and max.
    """
    display: str
    """
    Value as Live displays it, with units.
    """
    min: float
    """
    Lowest raw value. Plug-in parameters are often 0 to 1 regardless of their real range (docs/IMPLEMENTATION.md §6 question 13).
    """
    max: float
    """
    Highest raw value.
    """
    is_quantized: bool
    """
    True for stepped parameters (switches, mode lists).
    """


class SetInfo(BaseModel):
    """
    Set-wide transport settings.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    tempo: Annotated[float, Field(gt=0.0)]
    """
    Tempo in BPM.
    """
    time_signature: TimeSignature
    loop: Loop


class Mixer(BaseModel):
    """
    The track's mixer section.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    volume: Parameter
    pan: Parameter
    mute: bool
    """
    True when the track is muted (track activator off).
    """
    solo: bool
    """
    True when the track is soloed.
    """


class Send(BaseModel):
    """
    A send from this track to a return track.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    return_track: track_ref_schema.TrackRef
    level: Parameter


class Device(BaseModel):
    """
    A device in a track's chain.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    class_name: str
    """
    LOM class_name, such as "Compressor2", "PluginDevice" or "AuPluginDevice".
    """
    name: str
    """
    Display name of the device.
    """
    device_type: DeviceType
    """
    Built-in Live device, Max for Live device, or plug-in and its format. Live 11's API doesn't tell VST2 from VST3, so the companion reports every PluginDevice as vst3.
    """
    chain_index: Annotated[int, Field(ge=0)]
    """
    Position in the track's device chain, from 0.
    """
    latency_samples: Annotated[int | None, Field(ge=0)] = None
    """
    The device's effective latency in samples, from the Live API: its latency_in_samples, or for a rack the largest total across its chains, since Live reports 0 on the rack itself. Absent when unknown, as in offline snapshots. Added in 0.2.0.
    """
    parameters: list[Parameter]
    """
    Parameters Live exposes for the device. Plug-ins expose only those configured in Live.
    """


class Track(BaseModel):
    """
    One track and its mixer, sends and devices.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    track_ref: track_ref_schema.TrackRef
    kind: TrackKind
    group_parent: track_ref_schema.TrackRef | None = None
    """
    The group track this track is in. Absent when it isn't grouped.
    """
    output_routing: OutputRouting
    mixer: Mixer
    sends: list[Send]
    """
    One entry per return track this track can send to. Empty for returns and the master track.
    """
    devices: list[Device]
    """
    Devices on the track, in chain order. Racks appear as one device; their inner chains aren't listed in v0.
    """


class Snapshot(BaseModel):
    """
    Read-only view of the Live set, built by the companion device through the Live API (docs/IMPLEMENTATION.md §4.3).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Annotated[str, Field(pattern="^0\\.\\d+\\.\\d+$")]
    """
    Semver of this contract. v0 accepts any 0.x.y.
    """
    set: SetInfo
    tracks: list[Track]
    """
    Every track in the set, including returns and the master track.
    """
