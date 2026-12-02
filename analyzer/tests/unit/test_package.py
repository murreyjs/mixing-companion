"""The package imports and reports the version declared in pyproject.toml."""

import tomllib
from pathlib import Path

import mixcompanion

PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def test_version_matches_pyproject() -> None:
    with PYPROJECT.open("rb") as f:
        declared = tomllib.load(f)["project"]["version"]
    assert mixcompanion.__version__ == declared
