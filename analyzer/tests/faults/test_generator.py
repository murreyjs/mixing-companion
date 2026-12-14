"""The fault-suite generator (F5 REQ-10, Decision 14): determinism, the clean mix, and that each
fault does what it says. Every check here is plain numpy; the generator never imports analyzer
code and its tests check it without the measurements too, apart from the region table."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from functools import cache
from pathlib import Path

import numpy as np
import pytest
from faults import generate as gen
from faults.generate import Mix, Signal

from mixcompanion.audio import read_audio
from mixcompanion.measures.regions import REGIONS

FAULT_CASES = (
    "bass_boost_kick_region",
    "squash_kick",
    "compress_master",
    "narrow_master",
    "flip_keys_polarity",
    "keys_high_mid_hump",
    "hot_mix",
)
CONTROLS = ("clean_with_reference", "clean_no_reference", "clean_other_seed")
MONO = ("Kick", "Snare", "Bass")
STEREO = ("Keys", "Pad")

SizedFault = Callable[..., Mix]
"""A fault called with its size as a keyword argument."""


@cache
def _clean() -> Mix:
    return gen.clean_mix(gen.CLEAN_SEED)


def _db(power_ratio: float) -> float:
    return float(10 * np.log10(power_ratio))


def _region_power(signal: Signal, label: str) -> float:
    """Mean over channels of the spectrum's power inside the region's edges."""
    low, high = gen.REGIONS[label]
    spectrum = np.fft.rfft(signal, axis=0)
    freqs = np.fft.rfftfreq(signal.shape[0], d=1 / gen.SAMPLE_RATE)
    inside = (freqs >= low) & (freqs < high)
    return float(np.mean(np.abs(spectrum[inside]) ** 2))


def _crest_db(signal: Signal) -> float:
    peak = float(np.max(np.abs(signal)))
    rms = float(np.sqrt(np.mean(signal**2)))
    return float(20 * np.log10(peak / rms))


def _rms_db(signal: Signal) -> float:
    return _db(float(np.mean(signal**2)))


def _peak_dbfs(signal: Signal) -> float:
    return float(20 * np.log10(np.max(np.abs(signal))))


def _assert_same(a: Mix, b: Mix) -> None:
    assert a.tracks.keys() == b.tracks.keys()
    for name in a.tracks:
        np.testing.assert_array_equal(a.tracks[name], b.tracks[name], err_msg=name)
    np.testing.assert_array_equal(a.master, b.master)


# --- Layout -----------------------------------------------------------------------------------


def test_regions_match_the_analyzer_table() -> None:
    assert list(gen.REGIONS) == [r.label for r in REGIONS]
    for region in REGIONS:
        low, high = gen.REGIONS[region.label]
        assert low == pytest.approx(region.low_hz, rel=1e-12)
        assert high == pytest.approx(region.high_hz, rel=1e-12)


def test_clean_mix_has_the_six_tracks_at_48k_for_8_s() -> None:
    mix = _clean()
    assert tuple(mix.tracks) == gen.TRACK_NAMES == ("Kick", "Snare", "Hats", "Bass", "Keys", "Pad")
    assert gen.SAMPLE_RATE == 48_000
    for name, track in mix.tracks.items():
        assert track.dtype == np.float64, name
        assert track.shape[0] == gen.FRAMES == 8 * 48_000, name
    for name in MONO:
        assert mix.tracks[name].shape[1] == 1, name
    for name in STEREO:
        assert mix.tracks[name].shape[1] == 2, name
    assert mix.master.shape == (gen.FRAMES, 2)


def test_master_is_the_sum_with_mono_tracks_in_both_channels() -> None:
    mix = _clean()
    expected = np.zeros((gen.FRAMES, 2))
    for track in mix.tracks.values():
        expected += track  # a (frames, 1) track broadcasts into both channels
    np.testing.assert_allclose(gen.master(mix.tracks), expected, rtol=0, atol=1e-15)
    np.testing.assert_array_equal(mix.master, gen.master(mix.tracks))


def test_every_track_is_audible() -> None:
    for name, track in _clean().tracks.items():
        assert _rms_db(track) > -50, name


# --- Determinism ------------------------------------------------------------------------------


def test_same_seed_gives_identical_arrays() -> None:
    first = gen.clean_mix(gen.CLEAN_SEED)
    gen.clean_mix.cache_clear()  # render again rather than return the cached mix
    second = gen.clean_mix(gen.CLEAN_SEED)
    assert second is not first
    _assert_same(first, second)
    np.testing.assert_array_equal(
        gen.reference(gen.REFERENCE_SEED), gen.reference(gen.REFERENCE_SEED)
    )


def test_a_different_seed_changes_every_track() -> None:
    other = gen.clean_mix(gen.OTHER_SEED)
    for name, track in _clean().tracks.items():
        assert not np.array_equal(track, other.tracks[name]), name


def test_reference_is_the_clean_arrangement_from_its_own_seed() -> None:
    np.testing.assert_array_equal(
        gen.reference(gen.REFERENCE_SEED), gen.clean_mix(gen.REFERENCE_SEED).master
    )
    assert not np.array_equal(gen.reference(gen.REFERENCE_SEED), _clean().master)


# --- Sources sit where the faults need them ----------------------------------------------------


def test_kick_fundamental_is_in_the_63_region_and_bass_mainly_in_125() -> None:
    mix = _clean()
    kick = {label: _region_power(mix.tracks["Kick"], label) for label in gen.REGIONS}
    bass = {label: _region_power(mix.tracks["Bass"], label) for label in gen.REGIONS}
    assert max(kick, key=kick.__getitem__) == "63"
    assert max(bass, key=bass.__getitem__) == "125"


def test_clean_keys_channels_are_correlated() -> None:
    keys = _clean().tracks["Keys"]
    assert float(np.corrcoef(keys[:, 0], keys[:, 1])[0, 1]) > 0.5


def test_keys_have_energy_in_the_4000_region() -> None:
    keys = _clean().tracks["Keys"]
    assert _db(_region_power(keys, "4000") / _region_power(keys, "250")) > -40


# --- Faults -----------------------------------------------------------------------------------


def _changed_tracks(before: Mix, after: Mix) -> set[str]:
    return {n for n in before.tracks if not np.array_equal(before.tracks[n], after.tracks[n])}


@pytest.mark.parametrize(
    ("fault", "track"),
    [
        (gen.bass_boost_kick_region, "Bass"),
        (gen.squash_kick, "Kick"),
        (gen.flip_keys_polarity, "Keys"),
        (gen.keys_high_mid_hump, "Keys"),
    ],
)
def test_track_faults_change_only_their_track_and_resum_the_master(
    fault: gen.Fault, track: str
) -> None:
    clean = _clean()
    faulted = fault(clean)
    assert _changed_tracks(clean, faulted) == {track}
    np.testing.assert_array_equal(faulted.master, gen.master(faulted.tracks))


@pytest.mark.parametrize("fault", [gen.compress_master, gen.narrow_master])
def test_master_faults_leave_the_tracks_alone(fault: gen.Fault) -> None:
    clean = _clean()
    faulted = fault(clean)
    assert _changed_tracks(clean, faulted) == set()
    assert not np.array_equal(faulted.master, clean.master)


def test_the_clean_mix_is_read_only() -> None:
    mix = gen.clean_mix(gen.CLEAN_SEED)
    for array in (*mix.tracks.values(), mix.master):
        assert not array.flags.writeable


def test_faults_dont_modify_their_input() -> None:
    clean = _clean()
    copy = Mix({n: t.copy() for n, t in clean.tracks.items()}, clean.master.copy())
    for name in FAULT_CASES:
        getattr(gen, name)(clean)
    _assert_same(clean, copy)


@pytest.mark.parametrize(
    ("fault", "track", "region", "far_region"),
    [
        (gen.bass_boost_kick_region, "Bass", "63", "500"),
        (gen.keys_high_mid_hump, "Keys", "4000", "250"),
    ],
)
@pytest.mark.parametrize("gain_db", [3.0, 6.0])
def test_eq_faults_raise_their_region_by_the_set_gain(
    fault: SizedFault, track: str, region: str, far_region: str, gain_db: float
) -> None:
    clean = _clean().tracks[track]
    faulted = fault(_clean(), gain_db=gain_db).tracks[track]
    rise = _db(_region_power(faulted, region) / _region_power(clean, region))
    assert rise == pytest.approx(gain_db, abs=1.0)
    far = _db(_region_power(faulted, far_region) / _region_power(clean, far_region))
    assert far == pytest.approx(0.0, abs=0.5)


@pytest.mark.parametrize(
    ("fault", "size"),
    [
        (gen.bass_boost_kick_region, {"gain_db": 0.0}),
        (gen.keys_high_mid_hump, {"gain_db": 0.0}),
        (gen.narrow_master, {"side_gain_db": 0.0}),
        (gen.hot_mix, {"gain_db": 0.0}),
    ],
)
def test_a_fault_of_size_zero_is_the_clean_mix(fault: SizedFault, size: dict[str, float]) -> None:
    # F9 "applies the fix" by removing the fault.
    clean = _clean()
    faulted = fault(clean, **size)
    for name in clean.tracks:
        np.testing.assert_allclose(faulted.tracks[name], clean.tracks[name], rtol=0, atol=1e-12)
    np.testing.assert_allclose(faulted.master, clean.master, rtol=0, atol=1e-12)


def test_squash_kick_lowers_its_peak_to_rms_by_at_least_4_db() -> None:
    clean = _clean().tracks["Kick"]
    squashed = gen.squash_kick(_clean()).tracks["Kick"]
    assert _crest_db(clean) - _crest_db(squashed) >= 4.0


def test_compress_master_lowers_its_crest_by_at_least_3_db_at_about_the_same_rms() -> None:
    clean = _clean().master
    compressed = gen.compress_master(_clean()).master
    assert _crest_db(clean) - _crest_db(compressed) >= 3.0
    assert _rms_db(compressed) == pytest.approx(_rms_db(clean), abs=1.0)


def test_narrow_master_scales_the_side_and_keeps_the_mid() -> None:
    clean = _clean().master
    narrowed = gen.narrow_master(_clean(), side_gain_db=-12.0).master

    def mid(x: Signal) -> Signal:
        return (x[:, 0] + x[:, 1]) / 2

    def side(x: Signal) -> Signal:
        return (x[:, 0] - x[:, 1]) / 2

    np.testing.assert_allclose(mid(narrowed), mid(clean), rtol=0, atol=1e-12)
    np.testing.assert_allclose(side(narrowed), side(clean) * 10 ** (-12 / 20), rtol=0, atol=1e-12)
    assert _rms_db(side(clean)) > _rms_db(mid(clean)) - 20  # there is a side to narrow


def test_flip_keys_polarity_negates_the_right_channel() -> None:
    clean = _clean().tracks["Keys"]
    flipped = gen.flip_keys_polarity(_clean()).tracks["Keys"]
    np.testing.assert_array_equal(flipped[:, 0], clean[:, 0])
    np.testing.assert_array_equal(flipped[:, 1], -clean[:, 1])


def test_hot_mix_is_exactly_6_db_up_everywhere() -> None:
    clean = _clean()
    hot = gen.hot_mix(clean)
    gain = 10 ** (6 / 20)
    for name in clean.tracks:
        np.testing.assert_allclose(hot.tracks[name], clean.tracks[name] * gain, rtol=1e-15)
    np.testing.assert_allclose(hot.master, clean.master * gain, rtol=1e-15)


# --- Cases ------------------------------------------------------------------------------------


def test_cases_are_the_fault_classes_and_the_controls() -> None:
    assert [c.name for c in gen.CASES] == [*FAULT_CASES, *CONTROLS]


def _case(name: str) -> gen.Case:
    return next(c for c in gen.CASES if c.name == name)


def test_fault_cases_apply_their_fault_to_the_clean_mix_with_the_reference() -> None:
    for name in FAULT_CASES:
        case = _case(name)
        assert case.seed == gen.CLEAN_SEED, name
        assert case.reference_seed == gen.REFERENCE_SEED, name
        assert case.fault is getattr(gen, name), name


def test_controls() -> None:
    with_ref = _case("clean_with_reference")
    no_ref = _case("clean_no_reference")
    other = _case("clean_other_seed")
    assert (with_ref.seed, with_ref.fault, with_ref.reference_seed) == (
        gen.CLEAN_SEED,
        None,
        gen.REFERENCE_SEED,
    )
    assert (no_ref.seed, no_ref.fault, no_ref.reference_seed) == (gen.CLEAN_SEED, None, None)
    assert (other.seed, other.fault, other.reference_seed) == (
        gen.OTHER_SEED,
        None,
        gen.REFERENCE_SEED,
    )
    assert no_ref.reference() is None
    _assert_same(with_ref.mix(), _clean())


@pytest.mark.parametrize("name", [*FAULT_CASES, *CONTROLS])
def test_nothing_clips(name: str) -> None:
    case = _case(name)
    mix = case.mix()
    for track_name, track in mix.tracks.items():
        assert _peak_dbfs(track) < 0.0, track_name
    assert _peak_dbfs(mix.master) < 0.0
    ref = case.reference()
    if ref is not None:
        assert _peak_dbfs(ref) < 0.0


# --- Writing ----------------------------------------------------------------------------------


def test_write_case_writes_readable_float_wavs(tmp_path: Path) -> None:
    files = gen.write_case("flip_keys_polarity", tmp_path)
    mix = _case("flip_keys_polarity").mix()
    assert [p.stem for p in files.tracks] == list(gen.TRACK_NAMES)
    assert files.master.stem == gen.MASTER
    assert files.reference is not None
    for path, name in zip(files.tracks, gen.TRACK_NAMES, strict=True):
        audio = read_audio(path)
        assert audio.sample_rate == gen.SAMPLE_RATE
        np.testing.assert_array_equal(audio.samples, mix.tracks[name].astype(np.float32))
    np.testing.assert_array_equal(read_audio(files.master).samples, mix.master.astype(np.float32))
    np.testing.assert_array_equal(
        read_audio(files.reference).samples,
        gen.reference(gen.REFERENCE_SEED).astype(np.float32),
    )


def test_write_case_without_a_reference(tmp_path: Path) -> None:
    assert gen.write_case("clean_no_reference", tmp_path).reference is None


def test_write_case_rejects_an_unknown_case(tmp_path: Path) -> None:
    with pytest.raises(KeyError, match="no_such_case"):
        gen.write_case("no_such_case", tmp_path)


def test_the_script_writes_the_named_cases(tmp_path: Path) -> None:
    script = Path(gen.__file__)
    result = subprocess.run(
        [sys.executable, str(script), "--out", str(tmp_path), "hot_mix"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    written = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.wav"))
    assert written == sorted(
        [f"hot_mix/{n}.wav" for n in (*gen.TRACK_NAMES, gen.MASTER)] + ["hot_mix/reference.wav"]
    )
