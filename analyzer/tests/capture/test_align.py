"""Placing probe blocks on song position (F3 Phase 3, capture/align.py; goals REQ-7, REQ-8).

The aligner is pure: blocks in, arrays out. These tests use an 8 kHz rate so a 1 s capture is
8000 samples. Unless a test says otherwise, the beat position is the song position at 120 BPM.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pytest
from fake_probe import song_signal
from hypothesis import given, settings
from hypothesis import strategies as st

from mixcompanion.capture.align import AlignmentError, Block, Gap, ProbeCapture, align

RATE = 8000.0
LOOP = 12000
SAMPLES_PER_BEAT = 4000  # 120 BPM at 8 kHz


def blocks(
    start: int,
    end: int,
    sizes: Sequence[int] = (128,),
    *,
    channels: int = 2,
    delay: int = 0,
    playing: bool = True,
    tempo: float = 120.0,
) -> list[Block]:
    """Blocks covering song positions ``start .. end``, cycling through ``sizes``."""
    result: list[Block] = []
    position = start
    while position < end:
        size = min(sizes[len(result) % len(sizes)], end - position)
        result.append(
            Block(
                sequence=0,
                time_in_samples=position,
                ppq_position=position / SAMPLES_PER_BEAT,
                is_playing=playing,
                tempo=tempo,
                samples=song_signal(position, size, channels, delay),
            )
        )
        position += size
    return result


def stopped(at: int, count: int = 4, channels: int = 2) -> list[Block]:
    """Blocks a host sends while stopped: the same position, not playing."""
    return [
        Block(
            sequence=0,
            time_in_samples=at,
            ppq_position=at / SAMPLES_PER_BEAT,
            is_playing=False,
            tempo=120.0,
            samples=song_signal(at, 128, channels),
        )
        for _ in range(count)
    ]


def capture(*runs: list[Block], rate: float = RATE, channels: int = 2) -> ProbeCapture:
    """A probe capture from runs of blocks in arrival order, with sequence numbers filled in."""
    ordered = [block for run in runs for block in run]
    numbered = [
        Block(
            sequence=index,
            time_in_samples=block.time_in_samples,
            ppq_position=block.ppq_position,
            is_playing=block.is_playing,
            tempo=block.tempo,
            samples=block.samples,
        )
        for index, block in enumerate(ordered)
    ]
    return ProbeCapture(sample_rate=rate, channel_count=channels, blocks=numbered)


def lose(probe: ProbeCapture, *times: int) -> ProbeCapture:
    """The capture without the blocks at ``times``, as if they were lost: sequence numbers skip."""
    kept = [block for block in probe.blocks if block.time_in_samples not in times]
    return ProbeCapture(probe.sample_rate, probe.channel_count, kept)


def live_ramp(
    start_tempo: float, end_tempo: float, steps: int, blocks_per_step: int, size: int = 128
) -> tuple[list[Block], int]:
    """A pass from the loop start as Live 11 reports it under tempo automation.

    Live derives time_in_samples from the beat position at the current tempo, so it jumps at
    every tempo step, while the audio and the beat position run on without a break. Returns the
    blocks and the number of samples they really hold.
    """
    result: list[Block] = []
    real = 0
    ppq = 0.0
    for step in range(steps):
        tempo = start_tempo + (end_tempo - start_tempo) * step / (steps - 1)
        for _ in range(blocks_per_step):
            result.append(
                Block(
                    sequence=0,
                    time_in_samples=round(ppq * RATE * 60 / tempo),
                    ppq_position=ppq,
                    is_playing=True,
                    tempo=tempo,
                    samples=song_signal(real, size, 2),
                )
            )
            real += size
            ppq += size * tempo / (60 * RATE)
    return result, real


def _error(captures: dict[str, ProbeCapture], **kwargs: object) -> str:
    with pytest.raises(AlignmentError) as error:
        align(captures, **kwargs)  # type: ignore[arg-type]
    return error.value.code


def test_one_contiguous_probe_is_copied_exactly() -> None:
    result = align({"a": capture(blocks(0, LOOP))}, mode="span")
    assert (result.sample_rate, result.start, result.length) == (RATE, 0, LOOP)
    probe = result.probes["a"]
    assert probe.audio.dtype == np.float32
    assert np.array_equal(probe.audio, song_signal(0, LOOP, 2))
    assert probe.gaps == []
    assert probe.latency_offset == 0


def test_staggered_starts_keep_only_the_common_range() -> None:
    result = align(
        {"a": capture(blocks(0, LOOP)), "b": capture(blocks(3000, LOOP + 3000))}, mode="span"
    )
    assert (result.start, result.length) == (3000, LOOP - 3000)
    expected = song_signal(3000, LOOP - 3000, 2)
    assert np.array_equal(result.probes["a"].audio, expected)
    assert np.array_equal(result.probes["b"].audio, expected)


def test_gaps_are_filled_with_silence_and_reported() -> None:
    full = blocks(0, LOOP)
    result = align({"a": capture(full), "b": lose(capture(full), 4096, 4224)}, mode="span")
    b = result.probes["b"]
    assert b.gaps == [Gap(start=4096, length=256)]
    assert not b.audio[4096:4352].any()
    expected = song_signal(0, LOOP, 2)
    assert np.array_equal(b.audio[:4096], expected[:4096])
    assert np.array_equal(b.audio[4352:], expected[4352:])
    assert result.probes["a"].gaps == []


def test_gaps_outside_the_common_range_are_not_reported() -> None:
    holed = lose(capture(blocks(0, LOOP)), 1024)
    result = align({"a": capture(blocks(2000, LOOP)), "b": holed}, mode="span")
    assert result.start == 2000
    assert result.probes["b"].gaps == []


def test_loop_mode_takes_the_first_complete_pass() -> None:
    a = capture(blocks(5000, LOOP), blocks(0, LOOP), blocks(0, 3000))
    b = capture(blocks(7000, LOOP), blocks(0, LOOP), blocks(0, 500))
    result = align({"a": a, "b": b}, mode="loop")
    assert (result.start, result.length) == (0, LOOP)
    for probe in result.probes.values():
        assert np.array_equal(probe.audio, song_signal(0, LOOP, 2))


def test_loop_mode_ignores_passes_after_the_first_complete_one() -> None:
    first = blocks(0, LOOP, channels=2)
    later = blocks(0, LOOP, channels=2, delay=1)  # different audio on the next pass
    result = align({"a": capture(blocks(9000, LOOP), first, later, blocks(0, 100))}, mode="loop")
    assert np.array_equal(result.probes["a"].audio, song_signal(0, LOOP, 2))


def test_loop_mode_without_a_complete_pass_is_refused() -> None:
    assert _error({"a": capture(blocks(5000, LOOP), blocks(0, 9000))}, mode="loop") == (
        "no_complete_pass"
    )


def test_span_mode_uses_the_first_pass() -> None:
    result = align({"a": capture(blocks(0, 9000), blocks(0, 4000))}, mode="span")
    assert (result.start, result.length) == (0, 9000)


def test_pre_roll_samples_are_left_out() -> None:
    result = align({"a": capture(blocks(-300, 10000))}, mode="span")
    assert (result.start, result.length) == (0, 10000)
    assert np.array_equal(result.probes["a"].audio, song_signal(0, 10000, 2))


def test_stopped_blocks_are_left_out() -> None:
    result = align(
        {"a": capture(stopped(0), blocks(2000, 7000), stopped(7000), blocks(7000, LOOP))},
        mode="span",
    )
    assert (result.start, result.length) == (2000, LOOP - 2000)
    assert result.probes["a"].gaps == []
    assert np.array_equal(result.probes["a"].audio, song_signal(2000, LOOP - 2000, 2))


def test_playback_resumed_elsewhere_leaves_a_gap() -> None:
    result = align({"a": capture(blocks(0, 4000), stopped(4000), blocks(6000, LOOP))}, mode="span")
    assert (result.start, result.length) == (0, LOOP)
    assert result.probes["a"].gaps == [Gap(start=4000, length=2000)]
    assert np.array_equal(result.probes["a"].audio[6000:], song_signal(6000, LOOP - 6000, 2))


def test_tempo_steps_do_not_open_gaps() -> None:
    ramp, total = live_ramp(120.0, 90.0, steps=8, blocks_per_step=10)
    result = align({"a": capture(ramp)}, mode="span")
    assert (result.start, result.length) == (0, total)
    assert result.probes["a"].gaps == []
    assert np.array_equal(result.probes["a"].audio, song_signal(0, total, 2))
    assert (result.probes["a"].tempo_min, result.probes["a"].tempo_max) == (90.0, 120.0)


def test_a_tempo_increase_inside_a_loop_pass_is_not_a_wrap() -> None:
    ramp, total = live_ramp(90.0, 120.0, steps=8, blocks_per_step=10)
    before = blocks(40000, 40256)  # the end of the pass the probe was armed in
    after = blocks(0, 256)  # the next wrap
    result = align({"a": capture(before, ramp, after)}, mode="loop")
    assert (result.start, result.length) == (0, total)
    assert result.probes["a"].gaps == []
    assert np.array_equal(result.probes["a"].audio, song_signal(0, total, 2))


def test_block_size_changes_mid_stream_are_exact() -> None:
    sizes = (128, 128, 512, 64, 1, 1000, 37, 2048)
    result = align({"a": capture(blocks(0, LOOP, sizes))}, mode="span")
    assert np.array_equal(result.probes["a"].audio, song_signal(0, LOOP, 2))


def test_different_channel_counts_are_allowed() -> None:
    result = align(
        {
            "mono": capture(blocks(0, LOOP, channels=1), channels=1),
            "stereo": capture(blocks(0, LOOP)),
        },
        mode="span",
    )
    assert result.probes["mono"].audio.shape == (LOOP, 1)
    assert result.probes["stereo"].audio.shape == (LOOP, 2)


def test_latency_offsets_shift_a_probe_before_alignment() -> None:
    late = capture(blocks(0, LOOP, delay=64))  # this probe hears everything 64 samples late
    result = align({"a": capture(blocks(0, LOOP)), "b": late}, mode="span", offsets={"b": 64})
    assert (result.start, result.length) == (0, LOOP - 64)
    assert np.array_equal(result.probes["a"].audio, result.probes["b"].audio)
    assert result.probes["b"].latency_offset == 64
    assert result.probes["a"].latency_offset == 0


def test_tempo_range_covers_only_the_common_range() -> None:
    a = capture(blocks(0, 6000, tempo=90.0), blocks(6000, LOOP, tempo=126.0))
    b = capture(blocks(1000, 4000, tempo=120.0), blocks(4000, LOOP, tempo=124.0))
    result = align({"a": a, "b": b}, mode="span")
    assert (result.probes["a"].tempo_min, result.probes["a"].tempo_max) == (90.0, 126.0)
    assert (result.probes["b"].tempo_min, result.probes["b"].tempo_max) == (120.0, 124.0)


def test_max_length_trims_the_capture() -> None:
    result = align({"a": capture(blocks(0, LOOP))}, mode="span", max_length=8000)
    assert result.length == 8000
    assert result.probes["a"].audio.shape == (8000, 2)


def test_exactly_one_second_is_long_enough() -> None:
    assert align({"a": capture(blocks(0, 8000))}, mode="span").length == 8000


def test_mismatched_sample_rates_are_refused() -> None:
    captures = {"a": capture(blocks(0, LOOP)), "b": capture(blocks(0, LOOP), rate=44100.0)}
    assert _error(captures, mode="span") == "sample_rate_mismatch"


def test_captures_under_one_second_are_refused() -> None:
    assert _error({"a": capture(blocks(0, 7999))}, mode="span") == "too_short"


def test_no_probes_is_refused() -> None:
    assert _error({}, mode="span") == "no_probes"


def test_a_probe_that_never_played_is_refused() -> None:
    assert _error({"a": capture(blocks(0, LOOP)), "b": capture(stopped(0))}, mode="span") == (
        "no_audio"
    )


def test_probes_that_never_overlap_are_refused() -> None:
    captures = {"a": capture(blocks(0, 9000)), "b": capture(blocks(10000, 19000))}
    assert _error(captures, mode="span") == "no_overlap"


@settings(max_examples=60, deadline=None)
@given(
    sizes_a=st.lists(st.integers(1, 700), min_size=1, max_size=8),
    sizes_b=st.lists(st.integers(1, 700), min_size=1, max_size=8),
    start_a=st.integers(-500, 3000),
    start_b=st.integers(-500, 3000),
)
def test_same_signal_gives_bit_identical_wavs(
    sizes_a: list[int], sizes_b: list[int], start_a: int, start_b: int
) -> None:
    a = capture(blocks(start_a, start_a + LOOP, sizes_a))
    b = capture(blocks(start_b, start_b + LOOP, sizes_b))
    result = align({"a": a, "b": b}, mode="span")
    assert result.start == max(start_a, start_b, 0)
    assert result.length == min(start_a, start_b) + LOOP - result.start
    audio_a = result.probes["a"].audio
    assert audio_a.tobytes() == result.probes["b"].audio.tobytes()
    assert audio_a.tobytes() == song_signal(result.start, result.length, 2).tobytes()
