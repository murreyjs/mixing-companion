"""Places captured probe blocks on song position (F3; goals REQ-7, REQ-8, Decisions 6 and 7).

Pure functions, no I/O. Each probe's blocks arrive in sequence order with the host's
``time_in_samples`` and ``ppq_position``. The aligner:

1. keeps only playing blocks, and leaves out samples at negative positions (pre-roll);
2. splits the stream into passes wherever the beat position goes backwards while playing (a loop
   wrap);
3. picks one pass per probe: the first complete pass (``loop``), or the first pass (``span``);
4. places the pass's blocks end to end from the host position of its first block, and goes back
   to the host position only after a break in the sequence numbers (a lost frame or a stop);
5. shifts each probe by its latency offset, takes the song range every probe covers, and copies
   each probe's samples into it, with silence over gaps.

Live 11 derives ``time_in_samples`` from the beat position at the current tempo, so it jumps at
every tempo change while the audio runs on (goals Decision 7, updated in Phase 4). That's why
blocks are placed by counting samples, and wraps are found from the beat position: a tempo
increase moves ``time_in_samples`` backwards too. Block sizes can change at any block.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from numpy.typing import NDArray

Mode = Literal["loop", "span"]
"""``loop``: one complete loop pass, between two wraps. ``span``: the first pass, however long."""

MIN_SECONDS = 1.0

ERROR_CODES = (
    "no_probes",
    "sample_rate_mismatch",
    "no_audio",
    "no_complete_pass",
    "no_overlap",
    "too_short",
)


class AlignmentError(ValueError):
    """A capture can't be aligned. ``code`` is one of :data:`ERROR_CODES`."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True, eq=False)
class Block:
    """One host block from a probe. ``samples`` is float32, shaped (frames, channels)."""

    sequence: int
    time_in_samples: int
    ppq_position: float
    is_playing: bool
    tempo: float
    samples: NDArray[np.float32]

    @property
    def frame_count(self) -> int:
        return int(self.samples.shape[0])

    @property
    def end(self) -> int:
        """Host position just past the last sample."""
        return self.time_in_samples + self.frame_count


@dataclass(frozen=True, eq=False)
class ProbeCapture:
    """Everything one probe sent while armed, in arrival order."""

    sample_rate: float
    channel_count: int
    blocks: list[Block]


@dataclass(frozen=True)
class Gap:
    """Song samples ``start .. start + length`` that a probe didn't deliver; written as silence."""

    start: int
    length: int


@dataclass(frozen=True, eq=False)
class AlignedProbe:
    """One probe's audio over the aligned range, shaped (length, channels)."""

    audio: NDArray[np.float32]
    gaps: list[Gap]
    latency_offset: int
    tempo_min: float
    tempo_max: float


@dataclass(frozen=True, eq=False)
class Alignment:
    """The aligned capture: song samples ``start .. start + length`` for every probe."""

    sample_rate: float
    start: int
    length: int
    probes: dict[str, AlignedProbe] = field(default_factory=dict[str, AlignedProbe])


@dataclass(frozen=True, eq=False)
class _Pass:
    blocks: list[Block]
    wrapped_in: bool
    wrapped_out: bool = False


@dataclass(frozen=True, eq=False)
class _Placed:
    """A block and the song position its first sample is placed at."""

    position: int
    block: Block

    @property
    def end(self) -> int:
        return self.position + self.block.frame_count


def align(
    captures: Mapping[str, ProbeCapture],
    *,
    mode: Mode,
    offsets: Mapping[str, int] | None = None,
    max_length: int | None = None,
    min_seconds: float = MIN_SECONDS,
) -> Alignment:
    """Aligns every probe's capture on song position.

    ``offsets`` maps a probe to its latency in samples: a probe with offset ``k`` hears the song
    ``k`` samples late, so its samples move ``k`` earlier. ``max_length`` caps the result.
    Raises AlignmentError when the capture can't be aligned.
    """
    if not captures:
        raise AlignmentError("no_probes")
    rates = {capture.sample_rate for capture in captures.values()}
    if len(rates) > 1:
        raise AlignmentError("sample_rate_mismatch", ", ".join(str(r) for r in sorted(rates)))
    sample_rate = rates.pop()
    offsets = offsets or {}

    placed = {
        probe_id: _place(_choose_pass(probe_id, c, mode).blocks) for probe_id, c in captures.items()
    }
    extents = {
        probe_id: _extent(placed[probe_id], offsets.get(probe_id, 0)) for probe_id in captures
    }
    start = max(first for first, _ in extents.values())
    end = min(last for _, last in extents.values())
    if end <= start:
        raise AlignmentError("no_overlap", f"common range {start}..{end}")
    if max_length is not None:
        end = min(end, start + max_length)
    if end - start < min_seconds * sample_rate:
        raise AlignmentError("too_short", f"{end - start} samples at {sample_rate} Hz")

    probes = {
        probe_id: _render(
            placed[probe_id], captures[probe_id].channel_count, offsets.get(probe_id, 0), start, end
        )
        for probe_id in captures
    }
    return Alignment(sample_rate=sample_rate, start=start, length=end - start, probes=probes)


def _split_passes(blocks: Sequence[Block]) -> list[_Pass]:
    """Splits playing blocks into passes wherever the beat position goes back (a loop wrap)."""
    passes: list[_Pass] = []
    current: list[Block] = []
    previous_ppq: float | None = None
    for block in blocks:
        if not block.is_playing:
            continue
        if previous_ppq is not None and block.ppq_position < previous_ppq:
            passes.append(_Pass(current, wrapped_in=bool(passes), wrapped_out=True))
            current = []
        current.append(block)
        previous_ppq = block.ppq_position
    if current:
        passes.append(_Pass(current, wrapped_in=bool(passes)))
    return passes


def _choose_pass(probe_id: str, capture: ProbeCapture, mode: Mode) -> _Pass:
    # Blocks wholly in pre-roll carry no song samples; dropping them first keeps them from
    # starting a pass of their own.
    passes = _split_passes([b for b in capture.blocks if b.end > 0])
    if not passes:
        raise AlignmentError("no_audio", probe_id)
    if mode == "span":
        return passes[0]
    for candidate in passes:
        if candidate.wrapped_in and candidate.wrapped_out:
            return candidate
    raise AlignmentError("no_complete_pass", probe_id)


def _place(blocks: Sequence[Block]) -> list[_Placed]:
    """Places blocks end to end, going back to the host position after a sequence break."""
    placed: list[_Placed] = []
    for block in blocks:
        previous = placed[-1] if placed else None
        if previous is None or block.sequence != previous.block.sequence + 1:
            placed.append(_Placed(block.time_in_samples, block))
        else:
            placed.append(_Placed(previous.end, block))
    return placed


def _extent(placed: Sequence[_Placed], offset: int) -> tuple[int, int]:
    """Song range the placed pass covers, after the latency offset."""
    first = max(placed[0].position, 0)
    return first - offset, placed[-1].end - offset


def _render(
    placed: Sequence[_Placed], channels: int, offset: int, start: int, end: int
) -> AlignedProbe:
    audio = np.zeros((end - start, channels), dtype=np.float32)
    gaps: list[Gap] = []
    tempos: list[float] = []
    cursor = start
    for item in placed:
        block = item.block
        skip = max(0, -item.position)  # pre-roll samples
        block_start = item.position + skip - offset
        lo = max(block_start, start)
        hi = min(item.end - offset, end)
        if lo >= hi:
            continue
        if lo > cursor:
            gaps.append(Gap(start=cursor, length=lo - cursor))
        source = skip + lo - block_start
        audio[lo - start : hi - start] = block.samples[source : source + hi - lo]
        tempos.append(block.tempo)
        cursor = hi
    if cursor < end:
        gaps.append(Gap(start=cursor, length=end - cursor))
    if not tempos:
        tempos = [item.block.tempo for item in placed]
    return AlignedProbe(
        audio=audio,
        gaps=gaps,
        latency_offset=offset,
        tempo_min=min(tempos),
        tempo_max=max(tempos),
    )
