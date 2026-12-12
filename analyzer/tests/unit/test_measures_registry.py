"""The measurement registry and meta.measure_versions (F4 plan Phase 1)."""

import re
from dataclasses import dataclass

from mixcompanion.audio import Audio
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    MeasureVersion,
    Status,
)
from mixcompanion.measures import REGISTRY, measure_versions
from mixcompanion.measures.base import Measurement

SNAKE_CASE = re.compile(r"^[a-z][a-z0-9_]*$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


@dataclass(frozen=True)
class _Result:
    value: float


class _Fake:
    def __init__(self, name: str, version: str) -> None:
        self.name = name
        self.version = version

    def measure(self, audio: Audio) -> _Result:
        return _Result(float(audio.frames))


def test_fake_satisfies_the_protocol() -> None:
    measurement: Measurement[_Result] = _Fake("crest", "0.1.0")
    assert measurement.name == "crest"


def test_measure_versions_marks_every_measurement_placeholder() -> None:
    versions = measure_versions((_Fake("crest", "0.1.0"), _Fake("stereo", "0.2.0")))
    assert versions == {
        "crest": MeasureVersion(version="0.1.0", status=Status.placeholder),
        "stereo": MeasureVersion(version="0.2.0", status=Status.placeholder),
    }
    assert list(versions) == ["crest", "stereo"]


def test_measure_versions_defaults_to_the_registry() -> None:
    assert measure_versions() == measure_versions(REGISTRY)


def test_registry_names_are_unique_snake_case_with_semver() -> None:
    names = [m.name for m in REGISTRY]
    assert len(names) == len(set(names))
    for measurement in REGISTRY:
        assert SNAKE_CASE.match(measurement.name), measurement.name
        assert SEMVER.match(measurement.version), measurement.version
