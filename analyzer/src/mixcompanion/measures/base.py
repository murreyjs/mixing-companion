"""The interface every per-track measurement implements (F4).

A measurement has a snake_case `name` (its key in `meta.measure_versions`), a semver `version`,
and `measure`, which takes one track's audio and returns a frozen dataclass of results.
"""

from __future__ import annotations

from typing import Protocol, TypeVar

from mixcompanion.audio import Audio

R_co = TypeVar("R_co", covariant=True)


class Measurement(Protocol[R_co]):
    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    def measure(self, audio: Audio) -> R_co: ...
