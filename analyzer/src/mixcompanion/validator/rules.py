"""The suggestion validator (F6 REQ-6, REQ-7, goals.md Decision 3, ADR-002).

`validate` checks each suggestion against the report it cites and the snapshot that report was
measured with. It's a pure function: no store, no I/O, and the same input always gives the same
output. Every check runs and every reason is reported, in this order:

1. Citations: `uncited` with no finding IDs, else `unknown_finding` for each ID not in the report.
2. The track, by name: `unknown_track` when no track or more than one has it.
3. `wrong_track` when every cited, known finding is about other tracks. A finding about the
   master track may be addressed on any track, since a mix-bus problem can be fixed at a source.
4. The device on the track. "Mixer" is the track's mixer (volume and pan). `wrong_track` when
   it's only on other tracks, `device_not_found` when it's on none or twice on this one.
5. The parameter on the device, if one is named: `parameter_not_found`.
6. The range, if there's a value and the parameter was found: `out_of_range`, or a
   `range_unchecked` note when the range can't be known.

Names match case-sensitively first, then case-insensitively, as F4's file-to-track matching does.

The range is checked in the snapshot's raw scale when `value.unit` is `raw`. Otherwise only for a
built-in device whose `display` ends in the same unit and shows the same number as the raw
`value`, which means `min` and `max` are in that unit too. Plug-in parameters are often 0 to 1
whatever they control (ADR-004), so they're checked only in raw units. A quantized parameter must
land on a whole step.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_input_schema import (
    Suggestion,
    Value,
)
from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_output_schema import (
    Code,
    Code2,
    Note,
    RejectReason,
    Status,
    SuggestionResult,
    ValidateSuggestionsOutput,
)
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import Finding, MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import (
    DeviceType,
    Parameter,
    Snapshot,
    Track,
    TrackKind,
)
from mixcompanion.contracts.generated.snapshot.v0.track_ref_schema import TrackRef

MIXER = "mixer"
RAW = "raw"
MIXER_ALIASES = {"volume": 0, "pan": 1}
"""Short names for the mixer's parameters, as indexes into (volume, pan)."""

_UNITS: dict[str, tuple[str, float]] = {
    "db": ("dB", 1.0),
    "hz": ("Hz", 1.0),
    "khz": ("Hz", 1000.0),
    "ms": ("ms", 1.0),
    "s": ("s", 1.0),
    "%": ("%", 1.0),
    ":1": (":1", 1.0),
}
"""The units Live's built-in devices show, case-folded, as (unit, factor to that unit)."""

_DISPLAY = re.compile(r"^\s*(-?\d+(?:\.(\d+))?)\s*(dB|Hz|kHz|ms|s|%|:\s*1)\s*$")


def _find[T](name: str, items: Sequence[T], key: Callable[[T], str]) -> list[T]:
    exact = [item for item in items if key(item) == name]
    if exact:
        return exact
    folded = name.casefold()
    return [item for item in items if key(item).casefold() == folded]


def _names(names: Sequence[str]) -> str:
    return ", ".join(repr(n) for n in names)


def _on(ref: TrackRef, track: Track) -> bool:
    return ref.lom_id == track.track_ref.lom_id or ref.name == track.track_ref.name


@dataclass(frozen=True)
class _Display:
    number: float
    """In `unit`, after kHz is converted to Hz."""
    unit: str
    tolerance: float
    """Half the display's last digit: how far the raw value may be from `number`."""


def _display(text: str) -> _Display | None:
    match = _DISPLAY.match(text)
    if match is None:
        return None
    unit, factor = _UNITS[re.sub(r"\s", "", match.group(3)).casefold()]
    decimals = len(match.group(2) or "")
    return _Display(float(match.group(1)) * factor, unit, 0.5 * 10.0**-decimals * factor + 1e-9)


class _Check:
    """The reasons and notes for one suggestion."""

    def __init__(self) -> None:
        self.reasons: list[RejectReason] = []
        self.notes: list[Note] = []

    def reject(self, code: Code, message: str) -> None:
        self.reasons.append(RejectReason(code=code, message=message))

    def unchecked(self, message: str) -> None:
        self.notes.append(Note(code=Code2.range_unchecked, message=message))


def _citations(check: _Check, cited: list[str], findings: dict[str, Finding]) -> None:
    if not cited:
        check.reject(Code.uncited, "the suggestion cites no finding")
    for finding_id in cited:
        if finding_id not in findings:
            check.reject(Code.unknown_finding, f"the report has no finding {finding_id}")


def _findings_track(
    check: _Check, track: Track, cited: list[Finding], masters: list[Track]
) -> None:
    for finding in cited:
        for ref in finding.tracks:
            if _on(ref, track) or any(_on(ref, m) for m in masters):
                return
    if cited:
        about = sorted({ref.name for f in cited for ref in f.tracks})
        ids = ", ".join(f.id for f in cited)
        check.reject(
            Code.wrong_track,
            f"the cited findings ({ids}) are about {_names(about)}, not {track.track_ref.name!r}",
        )


def _parameters(
    check: _Check, suggestion: Suggestion, track: Track, snapshot: Snapshot
) -> tuple[list[Parameter], bool, str] | None:
    """The device's parameters, whether it's built in, and its name; None if not found."""
    name = suggestion.device
    if name.casefold() == MIXER:
        return [track.mixer.volume, track.mixer.pan], True, "Mixer"
    found = _find(name, track.devices, lambda d: d.name)
    if len(found) == 1:
        device = found[0]
        return list(device.parameters), device.device_type is DeviceType.builtin, device.name
    others = [
        t.track_ref.name
        for t in snapshot.tracks
        if t is not track and _find(name, t.devices, lambda d: d.name)
    ]
    here = track.track_ref.name
    if found or not others:
        devices = [d.name for d in track.devices]
        check.reject(
            Code.device_not_found,
            f"no single device named {name!r} on {here!r}; devices: {_names(devices)}",
        )
    else:
        check.reject(Code.wrong_track, f"{name!r} is on {_names(others)}, not {here!r}")
    return None


def _parameter(
    check: _Check, name: str, parameters: list[Parameter], device: str
) -> Parameter | None:
    found = _find(name, parameters, lambda p: p.name)
    alias = MIXER_ALIASES.get(name.casefold())
    if not found and device == "Mixer" and alias is not None:
        found = [parameters[alias]]
    if len(found) == 1:
        return found[0]
    check.reject(
        Code.parameter_not_found,
        f"no single parameter named {name!r} on {device!r}; "
        f"parameters: {_names([p.name for p in parameters])}",
    )
    return None


def _range(check: _Check, parameter: Parameter, value: Value, builtin: bool) -> None:
    lowest, highest = parameter.min, parameter.max
    amount, unit = value.amount, RAW
    if value.unit.casefold() != RAW:
        if not builtin:
            check.unchecked(
                f"{parameter.name!r} is a plug-in parameter; its range is only known in raw "
                f"units ({lowest:g} to {highest:g})"
            )
            return
        display = _display(parameter.display)
        if display is None:
            check.unchecked(f"{parameter.name!r} shows {parameter.display!r}, with no known unit")
            return
        unit, factor = _UNITS.get(value.unit.casefold(), (value.unit, 1.0))
        if unit != display.unit:
            check.unchecked(
                f"{value.unit!r} doesn't match {parameter.name!r}, which shows "
                f"{parameter.display!r}"
            )
            return
        if abs(display.number - parameter.value) > display.tolerance:
            check.unchecked(
                f"{parameter.name!r} shows {parameter.display!r} but its range "
                f"({lowest:g} to {highest:g}) isn't in {unit}; give a raw value to check it"
            )
            return
        amount *= factor
    target = parameter.value + amount if value.relative else amount
    margin = 1e-9 * max(1.0, abs(lowest), abs(highest))
    if not lowest - margin <= target <= highest + margin:
        check.reject(
            Code.out_of_range,
            f"{parameter.name!r} would be {target:g} {unit}, outside {lowest:g} to {highest:g}",
        )
    elif parameter.is_quantized and abs(target - lowest - round(target - lowest)) > margin:
        check.reject(
            Code.out_of_range,
            f"{parameter.name!r} is stepped; {target:g} isn't on a whole step",
        )


def _validate(suggestion: Suggestion, findings: dict[str, Finding], snapshot: Snapshot) -> _Check:
    check = _Check()
    cited = [f.root for f in suggestion.finding_ids]
    _citations(check, cited, findings)
    tracks = _find(suggestion.track, snapshot.tracks, lambda t: t.track_ref.name)
    if len(tracks) != 1:
        names = [t.track_ref.name for t in tracks or snapshot.tracks]
        what = "tracks match" if tracks else "tracks"
        check.reject(
            Code.unknown_track,
            f"no single track named {suggestion.track!r}; {what}: {_names(names)}",
        )
        return check
    track = tracks[0]
    masters = [t for t in snapshot.tracks if t.kind is TrackKind.master]
    known = [findings[i] for i in cited if i in findings]
    _findings_track(check, track, known, masters)
    resolved = _parameters(check, suggestion, track, snapshot)
    if resolved is None:
        return check
    parameters, builtin, device = resolved
    if suggestion.parameter is None:
        check.unchecked("no parameter is named, so there's no range to check")
        return check
    parameter = _parameter(check, suggestion.parameter, parameters, device)
    if parameter is None:
        return check
    if suggestion.value is None:
        check.unchecked("the suggestion has no structured value")
        return check
    _range(check, parameter, suggestion.value, builtin)
    return check


def validate(
    report: MixReport, snapshot: Snapshot, suggestions: Sequence[Suggestion]
) -> ValidateSuggestionsOutput:
    """One result per suggestion, in input order. Accepted when there's no reason to reject."""
    findings = {f.id: f for f in report.findings}
    results: list[SuggestionResult] = []
    for index, suggestion in enumerate(suggestions):
        check = _validate(suggestion, findings, snapshot)
        fields: dict[str, Any] = {"notes": check.notes} if check.notes else {}
        results.append(
            SuggestionResult(
                index=index,
                status=Status.rejected if check.reasons else Status.accepted,
                reasons=check.reasons,
                **fields,
            )
        )
    return ValidateSuggestionsOutput(report_id=report.meta.report_id, results=results)
