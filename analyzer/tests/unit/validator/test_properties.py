"""The validator never raises (F6 plan.md Phase 3).

Any suggestion the input schema accepts gets a result: names are drawn from the F6 snapshot's
track, device and parameter names (in any case) and from random text, and values from any
finite number in any unit the validator knows or doesn't.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_input_schema import Suggestion
from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_output_schema import Status
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.validator import validate

F6 = Path(__file__).resolve().parents[2] / "fixtures" / "f6"
REPORT = MixReport.model_validate_json((F6 / "report.json").read_bytes())
SNAPSHOT = Snapshot.model_validate_json((F6 / "snapshot.json").read_bytes())

TRACKS = [t.track_ref.name for t in SNAPSHOT.tracks]
DEVICES = ["Mixer", *(d.name for t in SNAPSHOT.tracks for d in t.devices)]
PARAMETERS = [
    "Volume",
    "Pan",
    *(p.name for t in SNAPSHOT.tracks for d in t.devices for p in d.parameters),
]
UNITS = ["raw", "dB", "Hz", "kHz", "ms", "s", "%", ":1"]


def _name(known: list[str]) -> st.SearchStrategy[str]:
    text = st.text(min_size=1, max_size=12)
    cased = st.sampled_from(known).flatmap(lambda n: st.sampled_from([n, n.lower(), n.upper()]))
    return st.one_of(st.sampled_from(known), cased, text)


values = st.fixed_dictionaries(
    {
        "amount": st.floats(allow_nan=False, allow_infinity=False),
        "unit": st.one_of(st.sampled_from(UNITS), st.text(min_size=1, max_size=4)),
        "relative": st.booleans(),
    }
)

suggestions = st.fixed_dictionaries(
    {
        "finding_ids": st.lists(st.from_regex(r"\Af[0-9]{1,2}\Z"), max_size=3),
        "track": _name(TRACKS),
        "device": _name(DEVICES),
        "change": st.just("change"),
        "rationale": st.just("why"),
    },
    optional={"parameter": _name(PARAMETERS), "value": values},
)


@settings(max_examples=300, deadline=None)
@given(st.lists(suggestions, min_size=1, max_size=5))
def test_the_validator_never_raises(rows: list[dict[str, Any]]) -> None:
    output = validate(REPORT, SNAPSHOT, [Suggestion.model_validate(r) for r in rows])
    assert [r.index for r in output.results] == list(range(len(rows)))
    for result in output.results:
        assert (result.status is Status.accepted) == (not result.reasons)
