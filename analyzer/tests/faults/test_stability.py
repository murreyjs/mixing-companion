"""Finding key stability (F5 goals.md Testing Requirements, Decision 4): keys are the same across
runs, and a fault whose size changes keeps its key while its severity rises. F9 matches findings
before and after a change by key, so a key must not depend on how big the problem is."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from faults import generate as gen

from tests.faults.run import analyze, analyze_with_masking

Sized = Callable[[gen.Mix, float], gen.Mix]


def _findings(mix: gen.Mix, folder: Path, *, masking: bool = False) -> list[dict[str, Any]]:
    files = gen.write_mix(mix, gen.reference(gen.REFERENCE_SEED), folder)
    if masking:  # masking is off in reports (Phase 9); its case turns it on
        return analyze_with_masking(files)["findings"]
    return analyze(files, folder)["findings"]


def _hump(mix: gen.Mix, size: float) -> gen.Mix:
    return gen.keys_high_mid_hump(mix, gain_db=size)


def _narrow(mix: gen.Mix, size: float) -> gen.Mix:
    return gen.narrow_master(mix, side_gain_db=size)


def _bass(mix: gen.Mix, size: float) -> gen.Mix:
    return gen.bass_boost_kick_region(mix, gain_db=size)


def _top(findings: list[dict[str, Any]], type_: str) -> dict[str, Any]:
    return max((f for f in findings if f["type"] == type_), key=lambda f: f["severity"])


SIZED = [
    pytest.param(
        _hump,
        "reference_delta",
        (6.0, 9.0, 12.0),
        "reference_delta:energy_db:3:4000",
        id="keys_high_mid_hump",
    ),
    pytest.param(_narrow, "stereo", (-6.0, -9.0, -12.0), "stereo:width:3", id="narrow_master"),
    pytest.param(
        _bass,
        "masking",
        (3.0, 6.0, 9.0),
        "masking:band_overlap:11+14:63",
        id="bass_boost_kick_region",
        marks=pytest.mark.xfail(
            strict=True,
            raises=AssertionError,
            reason="masking placeholder can't separate the suite (Decision 6)",
        ),
    ),
]


@pytest.mark.parametrize(("fault", "type_", "sizes", "key"), SIZED)
def test_key_is_stable_as_the_fault_grows(
    fault: Sized, type_: str, sizes: tuple[float, ...], key: str, tmp_path: Path
) -> None:
    clean = gen.clean_mix(gen.CLEAN_SEED)
    masking = type_ == "masking"
    tops = [
        _top(_findings(fault(clean, s), tmp_path / str(s), masking=masking), type_) for s in sizes
    ]
    assert [t["key"] for t in tops] == [key] * len(sizes)
    severities = [t["severity"] for t in tops]
    assert severities == sorted(severities) and len(set(severities)) == len(severities), severities


def test_keys_ids_and_severities_repeat_across_runs(tmp_path: Path) -> None:
    mix = gen.keys_high_mid_hump(gen.clean_mix(gen.CLEAN_SEED))
    first = _findings(mix, tmp_path / "a")
    second = _findings(mix, tmp_path / "b")
    assert first and first == second
