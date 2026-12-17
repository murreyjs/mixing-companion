"""The reference relation: measuring a reference file, the loudness-match gain and the region
deltas (F5 plan Phase 6, REQ-5, goals.md Decisions 9 and 10)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf  # pyright: ignore[reportMissingTypeStubs]

from mixcompanion.audio import Audio, AudioError, read_audio
from mixcompanion.measures.bands import BAND_ENERGIES
from mixcompanion.measures.crest import CREST
from mixcompanion.measures.loudness import LOUDNESS
from mixcompanion.measures.regions import REGIONS
from mixcompanion.measures.stereo import STEREO
from mixcompanion.relations.reference import (
    REFERENCE_VERSION,
    Levels,
    ReferenceDelta,
    measure_levels,
    measure_reference,
    reference_delta,
    set_reference_output,
)
from tests.schemas import ID_BASE, schema_errors

RATE = 48_000
SET_REFERENCE_OUTPUT_ID = f"{ID_BASE}mcp/v0/set-reference-output.schema.json"
R4000 = [r.label for r in REGIONS].index("4000")
R16000 = [r.label for r in REGIONS].index("16000")
TONES_HZ = (40.0, 63.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)


def tones(rate: int = RATE, seconds: float = 3.0, top_hz: float = 16000.0) -> Audio:
    """Stereo: one sine per octave region up to `top_hz`, slightly different per channel."""
    t = np.arange(round(seconds * rate)) / rate
    left = sum(0.05 * np.sin(2 * np.pi * f * t) for f in TONES_HZ if f <= top_hz)
    right = sum(0.05 * np.sin(2 * np.pi * f * t + 0.3) for f in TONES_HZ if f <= top_hz)
    return Audio(samples=np.stack([left, right], axis=1), sample_rate=rate)


def scaled(audio: Audio, gain_db: float) -> Audio:
    return Audio(samples=audio.samples * 10 ** (gain_db / 20), sample_rate=audio.sample_rate)


def write(path: Path, audio: Audio) -> Path:
    sf.write(path, audio.samples, audio.sample_rate, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
    return path


def hand_levels(lufs: float | None, regions: list[float]) -> Levels:
    return Levels(
        integrated_lufs=lufs, crest_db=12.0, width=0.2, region_db=np.array(regions, dtype=float)
    )


def defined(delta: ReferenceDelta) -> list[float]:
    return [d for d in delta.region_deltas_db if d is not None]


def test_version() -> None:
    assert REFERENCE_VERSION == "0.1.0"


# --- levels ------------------------------------------------------------------------------------


def test_measure_levels_uses_the_f4_measurements() -> None:
    audio = tones()
    levels = measure_levels(audio)
    assert levels.integrated_lufs == LOUDNESS.measure(audio).integrated_lufs
    assert levels.crest_db == CREST.measure(audio).crest_db
    assert levels.width == STEREO.measure(audio).width
    assert levels.region_db.shape == (len(REGIONS),)
    assert not np.isnan(levels.region_db).any()


def test_a_silent_file_has_no_loudness_and_no_regions() -> None:
    levels = measure_levels(Audio(samples=np.zeros((RATE, 2)), sample_rate=RATE))
    assert levels.integrated_lufs is None
    assert np.isnan(levels.region_db).all()


# --- the delta ---------------------------------------------------------------------------------


def test_identical_reference_gives_no_gain_and_no_delta() -> None:
    levels = measure_levels(tones())
    delta = reference_delta(levels, levels)
    assert delta is not None
    assert delta.loudness_match_gain_db == 0.0
    assert len(delta.region_deltas_db) == len(REGIONS)
    assert defined(delta) == [0.0] * len(REGIONS)


@pytest.mark.parametrize("gain_db", [-9.0, -3.5, 4.0])
def test_scaled_reference_gives_the_opposite_gain_and_the_same_deltas(gain_db: float) -> None:
    mix = tones()
    delta = reference_delta(measure_levels(mix), measure_levels(scaled(mix, gain_db)))
    assert delta is not None
    assert delta.loudness_match_gain_db == pytest.approx(-gain_db, abs=1e-9)
    assert defined(delta) == pytest.approx([0.0] * len(REGIONS), abs=1e-9)


def test_delta_is_mix_minus_the_matched_reference() -> None:
    mix = hand_levels(-10.0, [-30.0 + i for i in range(len(REGIONS))])
    reference = hand_levels(-14.0, [-35.0] * len(REGIONS))
    delta = reference_delta(mix, reference)
    assert delta is not None
    assert delta.loudness_match_gain_db == pytest.approx(4.0)
    # mix - (reference + gain): the reference is raised 4 dB to the mix's loudness first.
    assert delta.region_deltas_db == pytest.approx([1.0 + i for i in range(len(REGIONS))])


def test_a_region_silent_on_either_side_has_no_delta() -> None:
    mix_regions = [-30.0] * len(REGIONS)
    reference_regions = [-30.0] * len(REGIONS)
    mix_regions[0] = math.nan
    reference_regions[R16000] = math.nan
    delta = reference_delta(hand_levels(-14.0, mix_regions), hand_levels(-14.0, reference_regions))
    assert delta is not None
    assert delta.region_deltas_db[0] is None
    assert delta.region_deltas_db[R16000] is None
    assert len(defined(delta)) == len(REGIONS) - 2


@pytest.mark.parametrize(("mix_lufs", "reference_lufs"), [(None, -14.0), (-14.0, None)])
def test_no_loudness_on_either_side_means_no_delta(
    mix_lufs: float | None, reference_lufs: float | None
) -> None:
    regions = [-30.0] * len(REGIONS)
    assert reference_delta(
        hand_levels(mix_lufs, regions), hand_levels(reference_lufs, regions)
    ) is (None)


def test_a_reference_at_another_rate_is_measured_at_its_own_rate() -> None:
    delta = reference_delta(measure_levels(tones(48_000)), measure_levels(tones(44_100)))
    assert delta is not None
    assert delta.loudness_match_gain_db == pytest.approx(0.0, abs=0.1)
    assert len(defined(delta)) == len(REGIONS)
    assert defined(delta) == pytest.approx([0.0] * len(REGIONS), abs=0.5)


def test_a_region_above_the_reference_nyquist_is_skipped() -> None:
    mix = measure_levels(tones(48_000, top_hz=4000.0))
    reference = measure_levels(tones(16_000, top_hz=4000.0))
    assert not math.isnan(mix.region_db[R16000])
    assert math.isnan(reference.region_db[R16000])
    delta = reference_delta(mix, reference)
    assert delta is not None
    assert delta.region_deltas_db[R16000] is None
    assert delta.region_deltas_db[R4000] == pytest.approx(0.0, abs=0.5)


# --- the reference file ------------------------------------------------------------------------


def test_measure_reference_reads_any_rate_and_length(tmp_path: Path) -> None:
    path = write(tmp_path / "ref.wav", tones(44_100, seconds=2.3))
    summary = measure_reference(path)
    audio = read_audio(path)
    assert summary.path == path
    assert summary.sample_rate == 44_100
    assert summary.levels.integrated_lufs == LOUDNESS.measure(audio).integrated_lufs
    assert summary.levels.width == STEREO.measure(audio).width
    assert summary.bands == BAND_ENERGIES.measure(audio)


def test_an_unreadable_reference_raises_audio_error(tmp_path: Path) -> None:
    path = tmp_path / "missing.wav"
    with pytest.raises(AudioError, match=r"missing\.wav"):
        measure_reference(path)


def test_a_silent_reference_is_measured_without_loudness(tmp_path: Path) -> None:
    path = write(tmp_path / "silent.wav", Audio(np.zeros((RATE, 2)), RATE))
    summary = measure_reference(path)
    assert summary.levels.integrated_lufs is None
    assert reference_delta(measure_levels(tones()), summary.levels) is None


def test_set_reference_output_validates_against_the_schema(tmp_path: Path) -> None:
    path = write(tmp_path / "ref.wav", tones(44_100))
    summary = measure_reference(path)
    delta = reference_delta(measure_levels(scaled(tones(), -3.0)), summary.levels)
    assert delta is not None
    output = set_reference_output(summary, delta.loudness_match_gain_db)
    data = output.model_dump(mode="json")
    assert schema_errors(SET_REFERENCE_OUTPUT_ID, data) == []
    assert data["path"] == str(path)
    assert data["loudness_match_gain_db"] == pytest.approx(-3.0, abs=0.1)
    assert len(data["band_energies"]) == len(summary.bands.energies)
    # Report rounding (Decision 13): dB to 0.01, width to 0.001.
    assert data["integrated_lufs"] == round(data["integrated_lufs"], 2)
    assert data["width"] == round(data["width"], 3)
