"""Audio input for the measurements (F4).

Every measurement takes an `Audio`: float64 samples shaped (frames, channels) with one or two
channels. `read_set` reads the files of one analysis, which must share a sample rate, and cuts
them to the shortest (F4 goals.md Decision 13).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf  # pyright: ignore[reportMissingTypeStubs]
from numpy.typing import NDArray

MAX_CHANNELS = 2


class AudioError(ValueError):
    """An audio file can't be analyzed. The message names the file."""


@dataclass(frozen=True)
class Audio:
    """Samples shaped (frames, channels), float64, at `sample_rate` Hz."""

    samples: NDArray[np.float64]
    sample_rate: int
    path: Path | None = None

    @property
    def frames(self) -> int:
        return int(self.samples.shape[0])

    @property
    def channels(self) -> int:
        return int(self.samples.shape[1])

    @property
    def duration_seconds(self) -> float:
        return self.frames / self.sample_rate


@dataclass(frozen=True)
class AudioSet:
    """The files of one analysis, in argument order, cut to a common length."""

    audios: tuple[Audio, ...]
    sample_rate: int
    trimmed_frames: tuple[int, ...]
    """Frames cut from the end of each file, in the same order as `audios`."""

    @property
    def frames(self) -> int:
        return self.audios[0].frames


def read_audio(path: Path | str) -> Audio:
    """Reads a mono or stereo file as float64. Raises AudioError for anything else."""
    path = Path(path)
    try:
        data, rate = sf.read(path, dtype="float64", always_2d=True)  # pyright: ignore[reportUnknownMemberType]
    except (sf.LibsndfileError, OSError) as error:
        raise AudioError(f"{path}: can't read audio ({error})") from error
    samples = np.ascontiguousarray(data, dtype=np.float64)
    channels = samples.shape[1]
    if channels > MAX_CHANNELS:
        raise AudioError(f"{path}: {channels} channels; only mono and stereo are supported")
    if samples.shape[0] == 0:
        raise AudioError(f"{path}: no audio (0 frames)")
    return Audio(samples=samples, sample_rate=int(rate), path=path)


def read_set(paths: Sequence[Path | str]) -> AudioSet:
    """Reads files that share a sample rate and cuts them all to the shortest."""
    if not paths:
        raise AudioError("no files to analyze")
    audios = [read_audio(p) for p in paths]
    rates = {a.sample_rate for a in audios}
    if len(rates) > 1:
        listing = ", ".join(f"{a.path} ({a.sample_rate} Hz)" for a in audios)
        raise AudioError(f"files have different sample rates: {listing}")
    frames = min(a.frames for a in audios)
    trimmed = tuple(a.frames - frames for a in audios)
    cut = tuple(
        a if a.frames == frames else Audio(a.samples[:frames], a.sample_rate, a.path)
        for a in audios
    )
    return AudioSet(audios=cut, sample_rate=audios[0].sample_rate, trimmed_frames=trimmed)
