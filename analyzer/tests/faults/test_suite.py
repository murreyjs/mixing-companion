"""The synthetic-fault suite as regression tests (F5 goals.md Testing Requirements,
docs/IMPLEMENTATION.md §5).

Each case is written to disk and run through `mixcompanion analyze` with the fixture snapshot
(and `--reference` when the case has one), exactly as a user would. A fault case passes when its
expected finding is the highest-severity finding of its type, on the expected tracks and region,
at or above the suite's severity threshold. A control passes when no finding reaches that
threshold.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from faults import generate as gen

from mixcompanion.cli import main
from mixcompanion.measures.regions import REGIONS
from tests.schemas import MIX_REPORT_ID, REPO_ROOT, schema_errors

FAULTS_DIR = REPO_ROOT / "tests" / "faults"
SNAPSHOT = FAULTS_DIR / "snapshot.json"
EXPECTED: dict[str, Any] = json.loads((FAULTS_DIR / "expected.json").read_text(encoding="utf-8"))
THRESHOLD: float = EXPECTED["severity_threshold"]

# Turned on as the pieces land: findings in Phases 4-6, tuning in Phase 7. A clean control
# needs both --reference and masking tuning, so Phase 6 moves it to _MASKING_UNTUNED.
_NO_FINDINGS_YET = pytest.mark.xfail(
    strict=True, reason="--reference (Phase 6) and finding rules (Phases 4-7)"
)
_NO_REFERENCE_YET = pytest.mark.xfail(strict=True, reason="--reference lands in F5 Phase 6")
# Decision 6's starting values flag Keys+Pad (500) and Bass+Pad (250) on the clean mix.
_MASKING_UNTUNED = pytest.mark.xfail(strict=True, reason="masking tuning lands in F5 Phase 7")


def _param(case: gen.Case) -> Any:
    if case.fault is not None:
        return pytest.param(case, id=case.name, marks=_NO_FINDINGS_YET)
    if case.reference_seed is not None:
        return pytest.param(case, id=case.name, marks=_NO_REFERENCE_YET)
    return pytest.param(case, id=case.name, marks=_MASKING_UNTUNED)


def _analyze(case: gen.Case, tmp_path: Path) -> dict[str, Any]:
    files = gen.write_case(case.name, tmp_path)
    out = tmp_path / "report.json"
    args = [
        "analyze",
        *map(str, files.tracks),
        "--master",
        str(files.master),
        "--snapshot",
        str(SNAPSHOT),
        "--out",
        str(out),
    ]
    if files.reference is not None:
        args += ["--reference", str(files.reference)]
    assert main(args) == 0
    report: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    assert schema_errors(MIX_REPORT_ID, report) == []
    return report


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


@pytest.mark.parametrize("case", [_param(c) for c in gen.CASES])
def test_case(case: gen.Case, tmp_path: Path) -> None:
    findings: list[dict[str, Any]] = _analyze(case, tmp_path)["findings"]
    expected: list[dict[str, Any]] = EXPECTED["cases"][case.name]
    if not expected:
        loud = [f for f in findings if f["severity"] >= THRESHOLD]
        assert loud == [], loud
    for entry in expected:
        _check_top(findings, entry)
