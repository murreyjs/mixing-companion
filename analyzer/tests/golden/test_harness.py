"""The golden harness: expected-value files and how a case is checked (F4 plan Phase 1)."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.golden.harness import (
    AUDIO_DIR,
    EXPECTED_DIR,
    Expected,
    GoldenCase,
    GoldenError,
    load_expected,
)


def _write_expected(root: Path, measure: str, cases: dict[str, Any]) -> None:
    (root / "expected").mkdir(parents=True, exist_ok=True)
    (root / "audio").mkdir(parents=True, exist_ok=True)
    for case in cases:
        (root / "audio" / f"{case}.wav").write_bytes(b"")
    (root / "expected" / f"{measure}.json").write_text(json.dumps({"cases": cases}))


def test_one_golden_case_per_case_and_field(tmp_path: Path) -> None:
    _write_expected(
        tmp_path,
        "crest",
        {
            "sine": {
                "peak_dbfs": {"value": 0.0, "tolerance": 0.01, "source": "analytic"},
                "crest_db": {"value": 3.01, "tolerance": 0.01, "source": "analytic"},
            },
            "silence": {
                "peak_dbfs": {"value": None, "tolerance": 0, "source": "analytic"},
            },
        },
    )
    cases = load_expected("crest", root=tmp_path)
    assert [c.id for c in cases] == ["sine-peak_dbfs", "sine-crest_db", "silence-peak_dbfs"]
    first = cases[0]
    assert first.measure == "crest"
    assert first.case == "sine"
    assert first.field == "peak_dbfs"
    assert first.expected == Expected(value=0.0, tolerance=0.01, source="analytic")
    assert first.wav == tmp_path / "audio" / "sine.wav"


def _case(value: float | None, tolerance: float = 0.01) -> GoldenCase:
    return GoldenCase(
        measure="crest",
        case="sine",
        field="crest_db",
        expected=Expected(value=value, tolerance=tolerance, source="analytic"),
        wav=Path("sine.wav"),
    )


def test_check_accepts_values_within_tolerance() -> None:
    _case(3.01).check(3.019)
    _case(3.01).check(3.001)


def test_check_rejects_values_outside_tolerance() -> None:
    with pytest.raises(AssertionError, match="sine-crest_db"):
        _case(3.01).check(3.03)


def test_check_handles_none() -> None:
    _case(None).check(None)
    with pytest.raises(AssertionError):
        _case(None).check(-90.0)
    with pytest.raises(AssertionError):
        _case(3.01).check(None)


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({"value": 1.0, "tolerance": 0.1, "source": "guess"}, "source"),
        ({"value": 1.0, "tolerance": -0.1, "source": "analytic"}, "tolerance"),
        ({"value": "1", "tolerance": 0.1, "source": "analytic"}, "value"),
        ({"value": 1.0, "source": "analytic"}, "tolerance"),
    ],
)
def test_malformed_entries_are_refused(tmp_path: Path, entry: dict[str, Any], message: str) -> None:
    _write_expected(tmp_path, "crest", {"sine": {"crest_db": entry}})
    with pytest.raises(GoldenError, match=message):
        load_expected("crest", root=tmp_path)


def test_a_case_without_audio_is_refused(tmp_path: Path) -> None:
    _write_expected(tmp_path, "crest", {"sine": {}})
    (tmp_path / "audio" / "sine.wav").unlink()
    with pytest.raises(GoldenError, match=r"sine\.wav"):
        load_expected("crest", root=tmp_path)


def test_a_missing_measure_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(GoldenError, match="nothing"):
        load_expected("nothing", root=tmp_path)


def test_committed_expected_files_load() -> None:
    # Phases 2-6 add these files. Each must load and point at committed audio.
    for path in sorted(EXPECTED_DIR.glob("*.json")):
        cases = load_expected(path.stem)
        assert cases, f"{path.name} has no cases"
        for case in cases:
            assert case.wav.parent == AUDIO_DIR
