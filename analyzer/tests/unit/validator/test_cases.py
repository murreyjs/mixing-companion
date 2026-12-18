"""The validator, table-driven (F6 plan.md Phase 3, REQ-6, REQ-7, goals.md Decision 3, §5).

Every row is one suggestion checked against the F6 fixture report (findings f1-f5) and snapshot:

- Drum Bus (group, to Master): Glue Compressor. f5 is about it.
- Kick (audio, to Drum Bus): EQ Eight, and Pro-Q 3 (VST3, every parameter 0 to 1). f3.
- Bass (midi, to Master): EQ Eight, Compressor. f4.
- Master: Limiter. f2. f1 is about Kick and Bass.

A row may edit the snapshot first, for the ambiguous-name cases the fixture doesn't have.
`notes` lists the note codes: `range_unchecked` whenever the suggestion's target was resolved but
its value couldn't be range-checked.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_input_schema import Suggestion
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.validator import validate
from tests.schemas import ID_BASE, schema_errors

F6 = Path(__file__).resolve().parents[2] / "fixtures" / "f6"
OUTPUT_ID = f"{ID_BASE}mcp/v0/validate-suggestions-output.schema.json"

REPORT = MixReport.model_validate_json((F6 / "report.json").read_bytes())
SNAPSHOT = Snapshot.model_validate_json((F6 / "snapshot.json").read_bytes())

SnapshotEdit = Callable[[Snapshot], Snapshot]


def _suggestion(**overrides: Any) -> dict[str, Any]:
    """A valid suggestion by default: cut EQ Eight band 1 on Kick by 3 dB, for f3."""
    data: dict[str, Any] = {
        "finding_ids": ["f3"],
        "track": "Kick",
        "device": "EQ Eight",
        "parameter": "1 Gain A",
        "change": "Cut band 1 by 3 dB",
        "rationale": "f3: the kick is louder than the goal",
        "value": {"amount": -3.0, "unit": "dB", "relative": True},
    }
    data.update(overrides)
    return {k: v for k, v in data.items() if v is not None}


def _value(amount: float, unit: str, *, relative: bool = False) -> dict[str, Any]:
    return {"amount": amount, "unit": unit, "relative": relative}


def _add_track_copy(name: str, lom_id: int) -> SnapshotEdit:
    """Adds a copy of Kick under another name."""

    def edit(snapshot: Snapshot) -> Snapshot:
        kick = snapshot.tracks[1]
        ref = kick.track_ref.model_copy(update={"name": name, "lom_id": lom_id})
        copy = kick.model_copy(update={"track_ref": ref})
        return snapshot.model_copy(update={"tracks": [*snapshot.tracks, copy]})

    return edit


def _second_eq_on_kick(snapshot: Snapshot) -> Snapshot:
    kick = snapshot.tracks[1]
    eq = kick.devices[0].model_copy(update={"chain_index": 2})
    tracks = list(snapshot.tracks)
    tracks[1] = kick.model_copy(update={"devices": [*kick.devices, eq]})
    return snapshot.model_copy(update={"tracks": tracks})


@dataclass(frozen=True)
class Case:
    name: str
    suggestion: dict[str, Any]
    status: str
    reasons: list[str] = field(default_factory=list[str])
    notes: list[str] = field(default_factory=list[str])
    edit: SnapshotEdit | None = None
    message: str | None = None
    """Text the first reason's message must contain."""


CASES = [
    # --- valid ---------------------------------------------------------------------------------
    Case("builtin parameter in display units, in range", _suggestion(), "accepted"),
    Case(
        "builtin frequency set in Hz",
        _suggestion(parameter="1 Frequency A", value=_value(120, "Hz")),
        "accepted",
    ),
    Case(
        "builtin frequency set in kHz is converted to Hz",
        _suggestion(parameter="1 Frequency A", value=_value(0.12, "kHz")),
        "accepted",
    ),
    Case(
        "Mixer volume, raw",
        _suggestion(device="Mixer", parameter="Track Volume", value=_value(0.75, "raw")),
        "accepted",
    ),
    Case(
        "Mixer volume by its short name",
        _suggestion(device="Mixer", parameter="Volume", value=_value(-0.05, "raw", relative=True)),
        "accepted",
    ),
    Case(
        "Mixer pan by its short name",
        _suggestion(device="Mixer", parameter="Pan", value=_value(-0.2, "raw")),
        "accepted",
    ),
    Case(
        "Master's mixer",
        _suggestion(
            finding_ids=["f2"],
            track="Master",
            device="Mixer",
            parameter="Master Volume",
            value=_value(0.8, "raw"),
        ),
        "accepted",
    ),
    Case(
        "case-insensitive track, device and parameter",
        _suggestion(track="kick", device="eq eight", parameter="1 gain a"),
        "accepted",
    ),
    Case(
        "exact case wins over a case-insensitive twin",
        _suggestion(),
        "accepted",
        edit=_add_track_copy("KICK", 99),
    ),
    # --- citations -----------------------------------------------------------------------------
    Case("uncited", _suggestion(finding_ids=[]), "rejected", ["uncited"]),
    Case("unknown finding", _suggestion(finding_ids=["f9"]), "rejected", ["unknown_finding"]),
    Case(
        "a known and an unknown finding",
        _suggestion(finding_ids=["f3", "f9"]),
        "rejected",
        ["unknown_finding"],
        message="f9",
    ),
    # --- tracks --------------------------------------------------------------------------------
    Case("unknown track", _suggestion(track="Snare"), "rejected", ["unknown_track"]),
    Case(
        "ambiguous track",
        _suggestion(track="KICK"),
        "rejected",
        ["unknown_track"],
        edit=_add_track_copy("kick", 99),
        message="'kick'",
    ),
    Case(
        "two tracks with the same name",
        _suggestion(),
        "rejected",
        ["unknown_track"],
        edit=_add_track_copy("Kick", 99),
    ),
    Case(
        "findings all about other tracks",
        _suggestion(finding_ids=["f4"]),
        "rejected",
        ["wrong_track"],
        message="Bass",
    ),
    Case(
        "one finding about this track is enough",
        _suggestion(finding_ids=["f4", "f1"]),
        "accepted",
    ),
    Case(
        "a master-track finding addressed on a source track",
        _suggestion(finding_ids=["f2"]),
        "accepted",
    ),
    # --- devices -------------------------------------------------------------------------------
    Case(
        "device on another track",
        _suggestion(device="Compressor", parameter="Threshold"),
        "rejected",
        ["wrong_track"],
        message="Bass",
    ),
    Case(
        "device on two other tracks",
        _suggestion(finding_ids=["f5"], track="Drum Bus"),
        "rejected",
        ["wrong_track"],
        message="Kick",
    ),
    Case(
        "device on no track",
        _suggestion(device="Saturator", parameter="Drive"),
        "rejected",
        ["device_not_found"],
    ),
    Case(
        "two devices with the same name on the track",
        _suggestion(),
        "rejected",
        ["device_not_found"],
        edit=_second_eq_on_kick,
    ),
    Case(
        "a device change with no parameter",
        _suggestion(finding_ids=["f5"], track="Drum Bus", device="Glue Compressor", parameter=None),
        "accepted",
        notes=["range_unchecked"],
    ),
    # --- parameters ----------------------------------------------------------------------------
    Case("parameter not found", _suggestion(parameter="Q"), "rejected", ["parameter_not_found"]),
    Case(
        "Mixer parameter not found",
        _suggestion(device="Mixer", parameter="Send A"),
        "rejected",
        ["parameter_not_found"],
    ),
    # --- ranges --------------------------------------------------------------------------------
    Case(
        "out of range, absolute",
        _suggestion(value=_value(20, "dB")),
        "rejected",
        ["out_of_range"],
        message="15",
    ),
    Case(
        "out of range, relative",
        _suggestion(
            finding_ids=["f4"],
            track="Bass",
            device="Compressor",
            parameter="Threshold",
            value=_value(-60, "dB", relative=True),
        ),
        "rejected",
        ["out_of_range"],
    ),
    Case("at the exact bound", _suggestion(value=_value(-15, "dB")), "accepted"),
    Case(
        "out of range in kHz",
        _suggestion(parameter="1 Frequency A", value=_value(30, "kHz")),
        "rejected",
        ["out_of_range"],
    ),
    Case(
        "quantized, off a step",
        _suggestion(parameter="1 Filter Type A", value=_value(2.5, "raw")),
        "rejected",
        ["out_of_range"],
        message="step",
    ),
    Case(
        "quantized, on a step",
        _suggestion(parameter="1 Filter Type A", value=_value(5, "raw")),
        "accepted",
    ),
    Case(
        "quantized, relative past the end",
        _suggestion(parameter="Device On", value=_value(1, "raw", relative=True)),
        "rejected",
        ["out_of_range"],
    ),
    Case(
        "plug-in 0 to 1 parameter given in dB",
        _suggestion(device="Pro-Q 3", parameter="Band 1 Gain"),
        "accepted",
        notes=["range_unchecked"],
    ),
    Case(
        "plug-in parameter given raw, out of range",
        _suggestion(device="Pro-Q 3", parameter="Band 1 Gain", value=_value(1.5, "raw")),
        "rejected",
        ["out_of_range"],
    ),
    Case(
        "plug-in parameter given raw, in range",
        _suggestion(device="Pro-Q 3", parameter="Band 1 Gain", value=_value(0.4, "raw")),
        "accepted",
    ),
    Case("no value", _suggestion(value=None), "accepted", notes=["range_unchecked"]),
    Case(
        "unit doesn't match the display",
        _suggestion(value=_value(100, "Hz")),
        "accepted",
        notes=["range_unchecked"],
    ),
    Case(
        "display with no unit",
        _suggestion(parameter="1 Resonance A", value=_value(2, "Q")),
        "accepted",
        notes=["range_unchecked"],
    ),
    Case(
        "display in dB but min and max raw (Mixer volume)",
        _suggestion(
            device="Mixer", parameter="Track Volume", value=_value(-2, "dB", relative=True)
        ),
        "accepted",
        notes=["range_unchecked"],
    ),
    Case(
        "ratio display that isn't the raw value",
        _suggestion(
            finding_ids=["f5"],
            track="Drum Bus",
            device="Glue Compressor",
            parameter="Ratio",
            value=_value(10, ":1"),
        ),
        "accepted",
        notes=["range_unchecked"],
    ),
    Case(
        "milliseconds in range",
        _suggestion(
            finding_ids=["f4"],
            track="Bass",
            device="Compressor",
            parameter="Attack",
            value=_value(30, "ms"),
        ),
        "accepted",
    ),
    Case(
        "milliseconds out of range",
        _suggestion(
            finding_ids=["f4"],
            track="Bass",
            device="Compressor",
            parameter="Release",
            value=_value(5000, "ms"),
        ),
        "rejected",
        ["out_of_range"],
    ),
    # --- several reasons -----------------------------------------------------------------------
    Case(
        "unknown finding and device on another track",
        _suggestion(finding_ids=["f9"], device="Compressor", parameter="Threshold"),
        "rejected",
        ["unknown_finding", "wrong_track"],
    ),
    Case(
        "uncited and unknown track",
        _suggestion(finding_ids=[], track="Snare"),
        "rejected",
        ["uncited", "unknown_track"],
    ),
    Case(
        "wrong findings and out of range",
        _suggestion(finding_ids=["f4"], value=_value(-20, "dB")),
        "rejected",
        ["wrong_track", "out_of_range"],
    ),
]


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_case(case: Case) -> None:
    snapshot = SNAPSHOT if case.edit is None else case.edit(SNAPSHOT)
    output = validate(REPORT, snapshot, [Suggestion.model_validate(case.suggestion)])
    assert output.report_id == REPORT.meta.report_id
    [result] = output.results
    assert result.index == 0
    assert result.status.value == case.status
    assert [r.code.value for r in result.reasons] == case.reasons
    assert [n.code.value for n in result.notes or []] == case.notes
    if case.message is not None:
        assert case.message in result.reasons[0].message
    data = json.loads(output.model_dump_json(exclude_unset=True))
    assert schema_errors(OUTPUT_ID, data) == []


def test_every_reason_code_and_the_note_are_covered() -> None:
    reasons = {code for case in CASES for code in case.reasons}
    notes = {code for case in CASES for code in case.notes}
    assert reasons == {
        "uncited",
        "unknown_finding",
        "unknown_track",
        "wrong_track",
        "device_not_found",
        "parameter_not_found",
        "out_of_range",
    }
    assert notes == {"range_unchecked"}


def test_a_mixed_batch_keeps_input_order() -> None:
    rows = [_suggestion(), _suggestion(finding_ids=[]), _suggestion(value=None)]
    output = validate(REPORT, SNAPSHOT, [Suggestion.model_validate(s) for s in rows])
    assert [(r.index, r.status.value) for r in output.results] == [
        (0, "accepted"),
        (1, "rejected"),
        (2, "accepted"),
    ]
    assert schema_errors(OUTPUT_ID, json.loads(output.model_dump_json(exclude_unset=True))) == []


def test_the_same_input_gives_the_same_output() -> None:
    rows = [Suggestion.model_validate(c.suggestion) for c in CASES if c.edit is None]
    assert validate(REPORT, SNAPSHOT, rows) == validate(REPORT, SNAPSHOT, rows)
