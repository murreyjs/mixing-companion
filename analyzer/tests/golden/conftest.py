"""Parametrizes golden tests: a module with `MEASURE = "<name>"` and a `golden` argument gets one
test per (case, field) in tests/golden/expected/<name>.json (see harness.py)."""

from __future__ import annotations

from types import ModuleType
from typing import cast

import pytest

from tests.golden.harness import load_expected


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "golden" not in metafunc.fixturenames:
        return
    module = cast(ModuleType, metafunc.module)  # pyright: ignore[reportUnknownMemberType]
    measure: object = getattr(module, "MEASURE", None)
    if not isinstance(measure, str):
        raise pytest.UsageError(f"{module.__name__} needs MEASURE = '<measure name>'")
    cases = load_expected(measure)
    metafunc.parametrize("golden", cases, ids=[c.id for c in cases])
