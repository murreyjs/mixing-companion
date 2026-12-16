"""The synthetic-fault suite as regression tests (F5 goals.md Testing Requirements,
docs/IMPLEMENTATION.md §5).

Each case is written to disk and run through `mixcompanion analyze` with the fixture snapshot
(and `--reference` when the case has one), exactly as a user would. A fault case passes when its
expected finding is the highest-severity finding of its type, on the expected tracks and region,
at or above the suite's severity threshold. A control passes when no finding reaches that
threshold. Every report's keys are unique and follow Decision 4's format.

Masking is off in reports (Phase 9), so no default report may carry a masking finding. The masking
expectations run as their own test on a report built with masking on (`analyze_with_masking`), a
strict xfail until a masking model can pass (Decision 6), so the controls still gate every other
rule.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from faults import generate as gen

from mixcompanion.measures.regions import REGIONS
from tests.faults.run import FAULTS_DIR, analyze, analyze_with_masking
from tests.unit.test_findings import KEY_PATTERN

EXPECTED: dict[str, Any] = json.loads((FAULTS_DIR / "expected.json").read_text(encoding="utf-8"))
THRESHOLD: float = EXPECTED["severity_threshold"]

# Masking can't pass the suite with the level-proximity placeholder (goals.md Decision 6, Phase 7
# note, and Open Questions): the clean mix's Keys+Pad (500) overlaps as much as the boosted
# Kick+Bass (63). The masking expectations stay strict xfails until a masking model that can
# tell them apart lands; every other expectation is checked for real.
_MASKING_DEFERRED = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="masking placeholder can't separate the suite (Decision 6, Phase 7)",
)

MASKING = "masking"


def _params(*, masking: bool) -> list[Any]:
    """The cases whose expectations are masking ones (`masking=True`) or not, as test params.
    A control has both: no masking finding and no other finding at the threshold."""
    params: list[Any] = []
    for case in gen.CASES:
        expected: list[dict[str, Any]] = EXPECTED["cases"][case.name]
        is_masking = any(e["type"] == MASKING for e in expected)
        if not expected or is_masking == masking:
            params.append(pytest.param(case, id=case.name))
    return params


def _analyze(case: gen.Case, tmp_path: Path) -> dict[str, Any]:
    return analyze(gen.write_case(case.name, tmp_path), tmp_path)


def _band(label: str) -> list[float]:
    region = next(r for r in REGIONS if r.label == label)
    return [round(region.low_hz, 1), round(region.high_hz, 1)]


def _check_top(findings: list[dict[str, Any]], expected: dict[str, Any]) -> None:
    of_type = [f for f in findings if f["type"] == expected["type"]]
    assert of_type, f"no {expected['type']} finding"
    top = max(of_type, key=lambda f: f["severity"])
    assert top["measure"] == expected["measure"], top
    assert sorted(t["name"] for t in top["tracks"]) == expected["tracks"], top
    if "region" in expected:
        band = top.get("band_hz")
        assert band is not None, top
        assert [band["low_hz"], band["high_hz"]] == _band(expected["region"]), top
        assert top["key"].endswith(f":{expected['region']}"), top
    else:
        assert "band_hz" not in top, top
    assert top["severity"] >= THRESHOLD, top


def _check_keys(findings: list[dict[str, Any]]) -> None:
    keys = [f["key"] for f in findings]
    assert len(set(keys)) == len(keys), keys
    for key in keys:
        assert KEY_PATTERN.match(key), key


def _check(case: gen.Case, findings: list[dict[str, Any]], *, masking: bool) -> None:
    expected = [e for e in EXPECTED["cases"][case.name] if (e["type"] == MASKING) == masking]
    if not EXPECTED["cases"][case.name]:
        loud = [
            f for f in findings if f["severity"] >= THRESHOLD and (f["type"] == MASKING) == masking
        ]
        assert loud == [], loud
    for entry in expected:
        _check_top(findings, entry)


@pytest.mark.parametrize("case", _params(masking=False))
def test_case(case: gen.Case, tmp_path: Path) -> None:
    findings: list[dict[str, Any]] = _analyze(case, tmp_path)["findings"]
    _check_keys(findings)
    _check(case, findings, masking=False)
    assert [f for f in findings if f["type"] == MASKING] == []  # masking is off (Phase 9)


@_MASKING_DEFERRED
@pytest.mark.parametrize("case", _params(masking=True))
def test_masking_case(case: gen.Case, tmp_path: Path) -> None:
    findings = analyze_with_masking(gen.write_case(case.name, tmp_path))["findings"]
    _check(case, findings, masking=True)
