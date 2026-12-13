"""Golden test harness (F4 goals.md Decision 9).

`tests/golden/expected/<measure>.json` holds, per generated case, the expected value of each
result field:

    {"cases": {"<case>": {"<field>": {"value": 1.0, "tolerance": 0.01, "source": "analytic"}}}}

`value` may be null (the measurement must return None). `source` is `analytic` (the answer comes
from maths) or `regression` (the Python output, frozen as the spec for native ports, ADR-005).
The audio for `<case>` is `tests/golden/audio/<case>.wav`, written by tools/gen_golden.py.

A golden test module sets `MEASURE = "<measure>"` and takes a `golden: GoldenCase` argument;
conftest.py parametrizes it with one case per (case, field).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal, cast

from mixcompanion.audio import Audio, read_audio

REPO_ROOT = Path(__file__).resolve().parents[3]
GOLDEN_DIR = REPO_ROOT / "tests" / "golden"
AUDIO_DIR = GOLDEN_DIR / "audio"
EXPECTED_DIR = GOLDEN_DIR / "expected"
CHECKSUMS = GOLDEN_DIR / "checksums.sha256"

Source = Literal["analytic", "regression"]
SOURCES: tuple[Source, ...] = ("analytic", "regression")


class GoldenError(ValueError):
    """An expected-value file is malformed."""


@dataclass(frozen=True)
class Expected:
    value: float | None
    tolerance: float
    source: Source


@dataclass(frozen=True)
class GoldenCase:
    measure: str
    case: str
    field: str
    expected: Expected
    wav: Path

    @property
    def audio(self) -> Audio:
        return _read_cached(self.wav)

    @property
    def id(self) -> str:
        return f"{self.case}-{self.field}"

    def check(self, actual: float | None) -> None:
        want = self.expected.value
        if want is None or actual is None:
            assert actual is None and want is None, f"{self.id}: expected {want}, got {actual}"
            return
        error = abs(actual - want)
        assert error <= self.expected.tolerance, (
            f"{self.id}: expected {want} ± {self.expected.tolerance}, got {actual} (off by {error})"
        )


@cache
def _read_cached(wav: Path) -> Audio:
    return read_audio(wav)


def _expected(where: str, entry: Any) -> Expected:
    if not isinstance(entry, dict):
        raise GoldenError(f"{where}: an entry is an object")
    fields = cast(dict[str, Any], entry)
    value = fields.get("value")
    tolerance = fields.get("tolerance")
    source = fields.get("source")
    if value is not None and (isinstance(value, bool) or not isinstance(value, int | float)):
        raise GoldenError(f"{where}: value must be a number or null, got {value!r}")
    if (
        isinstance(tolerance, bool)
        or not isinstance(tolerance, int | float)
        or not math.isfinite(tolerance)
        or tolerance < 0
    ):
        raise GoldenError(f"{where}: tolerance must be a number >= 0, got {tolerance!r}")
    if source not in SOURCES:
        raise GoldenError(f"{where}: source must be one of {SOURCES}, got {source!r}")
    return Expected(
        value=None if value is None else float(value),
        tolerance=float(tolerance),
        source=source,
    )


def load_expected(measure: str, root: Path = GOLDEN_DIR) -> list[GoldenCase]:
    """Every (case, field) of `expected/<measure>.json`, in file order."""
    path = root / "expected" / f"{measure}.json"
    if not path.is_file():
        raise GoldenError(f"no expected values for {measure}: {path} is missing")
    data = cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
    cases = cast(dict[str, dict[str, Any]], data.get("cases", {}))
    found: list[GoldenCase] = []
    for case, fields in cases.items():
        wav = root / "audio" / f"{case}.wav"
        if not wav.is_file():
            raise GoldenError(f"{path.name}: case {case} has no audio, {wav} is missing")
        for field, entry in fields.items():
            found.append(
                GoldenCase(
                    measure=measure,
                    case=case,
                    field=field,
                    expected=_expected(f"{path.name} {case}.{field}", entry),
                    wav=wav,
                )
            )
    return found
