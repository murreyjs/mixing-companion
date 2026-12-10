"""Typed wrapper around soundfile, which ships no type information (F3, Decision 8)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile  # pyright: ignore[reportMissingTypeStubs]
from numpy.typing import NDArray


def write_float32(path: Path, audio: NDArray[np.float32], sample_rate: int) -> None:
    """Writes ``audio`` (frames x channels) as a 32-bit float WAV, sample for sample."""
    soundfile.write(  # pyright: ignore[reportUnknownMemberType]
        str(path), audio, sample_rate, subtype="FLOAT", format="WAV"
    )


def read_float32(path: Path) -> tuple[NDArray[np.float32], int]:
    """Reads a WAV as float32 (frames x channels). Returns the samples and the sample rate."""
    data, rate = soundfile.read(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        str(path), dtype="float32", always_2d=True
    )
    return np.asarray(data, dtype=np.float32), int(rate)  # pyright: ignore[reportUnknownArgumentType]


def subtype(path: Path) -> str:
    """The file's sample format as soundfile names it, for example ``FLOAT``."""
    info = soundfile.info(str(path))  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return str(info.subtype)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
