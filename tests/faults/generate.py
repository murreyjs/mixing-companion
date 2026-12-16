"""The synthetic-fault suite: a generated clean mix, one injected fault per case, and clean
controls (F5 goals.md REQ-10 and Decision 14, docs/IMPLEMENTATION.md §5).

    uv run --project analyzer python tests/faults/generate.py --out DIR [CASE ...]

writes each named case (all of them by default) to DIR/<case>/ as one 32-bit float WAV per track,
Master.wav and, when the case has one, reference.wav.

It uses numpy and scipy.signal only and never imports analyzer code, so a fault can't be shaped
to fit a measurement. Expected findings are in expected.json and the fixture snapshot in
snapshot.json; see README.md.

**The clean mix.** Four bars at 120 BPM (8 s) at 48 kHz. Every source draws its variation (levels,
notes, voicings, noise) from one numpy PCG64 generator seeded by the case, in track order:

- Kick (mono): a 60 Hz sine hit with a short noise click, 10 ms at its peak and then 12 dB down,
  on beats 1 and 3 and the "and" of 3. Its fundamental sits in the 63 region.
- Snare (mono): band-passed noise (1-3 kHz) with a 200 Hz body on beats 2 and 4.
- Hats (mono): high-passed noise (above 7 kHz) on every eighth note.
- Bass (mono): one note per half bar from G2-D3, with harmonics and a sub-octave tone 14 dB
  down. It sits mainly in the 125 region, with some energy in 63.
- Keys (stereo): a three-note chord per half bar from G4-E5 with harmonics falling 1/k up to
  8 kHz, each note panned a little, so the channels correlate strongly. Mainly the 500 region.
- Pad (stereo): sustained G3-E4 chords, detuned between the channels, plus low independent
  noise. Mainly the 250 region, and most of the mix's side signal.

The master is the plain sum, mono tracks in both channels. The reference is the clean mix of
another seed: the same arrangement and levels, different draws.

**Faults** (each returns a new Mix; a track fault re-sums the master, a master fault acts after
the sum):

- `bass_boost_kick_region`: an RBJ peaking EQ on Bass at 63 Hz, Q 0.7, +6 dB.
- `squash_kick`: a static limiter on Kick, threshold 9 dB under its peak level, ratio 20, with
  makeup gain back to its original RMS.
- `compress_master`: a stereo-linked static compressor on the master, threshold 18 dB under its
  peak, ratio 4, makeup gain back to its original RMS.
- `narrow_master`: the master's side (L-R)/2 scaled by -12 dB, the mid kept.
- `flip_keys_polarity`: Keys' right channel negated.
- `keys_high_mid_hump`: an RBJ peaking EQ on Keys at 4 kHz, Q 0.5, +6 dB.
- `hot_mix`: every track and the master +6 dB.

A size of 0 (gain_db=0 or side_gain_db=0) gives the clean mix back, for F9's "fix applied".
"""

from __future__ import annotations

import argparse
import struct
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import (  # pyright: ignore[reportMissingTypeStubs]
    maximum_filter1d,  # pyright: ignore[reportUnknownVariableType]
)
from scipy.signal import (  # pyright: ignore[reportMissingTypeStubs]
    butter,  # pyright: ignore[reportUnknownVariableType]
    lfilter,  # pyright: ignore[reportUnknownVariableType]
    sosfilt,  # pyright: ignore[reportUnknownVariableType]
)

Signal = NDArray[np.float64]

SAMPLE_RATE = 48_000
SECONDS = 8.0
FRAMES = round(SAMPLE_RATE * SECONDS)
TRACK_NAMES: tuple[str, ...] = ("Kick", "Snare", "Hats", "Bass", "Keys", "Pad")
MASTER = "Master"
REFERENCE = "reference"
CLEAN_SEED = 1
OTHER_SEED = 2
REFERENCE_SEED = 3

_BEAT = 0.5  # seconds at 120 BPM
_BAR = 4 * _BEAT
_BARS = 4


def _third_octave_edges(n: int) -> tuple[float, float]:
    """Edges of the base-10 third-octave band n (0 = 1 kHz), as in measures/bands.py."""
    center = 1000 * 10 ** (n / 10)
    return center * 10 ** (-1 / 20), center * 10 ** (1 / 20)


def _regions() -> dict[str, tuple[float, float]]:
    # Bands n = -17 (20 Hz) to 13 (20 kHz). "31.5" holds the lowest four, then three per region.
    regions = {"31.5": (_third_octave_edges(-17)[0], _third_octave_edges(-14)[1])}
    labels = ("63", "125", "250", "500", "1000", "2000", "4000", "8000", "16000")
    for i, label in enumerate(labels):
        middle = -12 + 3 * i
        regions[label] = (_third_octave_edges(middle - 1)[0], _third_octave_edges(middle + 1)[1])
    return regions


REGIONS: dict[str, tuple[float, float]] = _regions()
"""The octave regions of F5 Decision 3: label -> (low Hz, high Hz)."""


@dataclass(frozen=True)
class Mix:
    """Tracks by name, each shaped (frames, channels), and the master, shaped (frames, 2)."""

    tracks: dict[str, Signal]
    master: Signal


Fault = Callable[[Mix], Mix]


# --- Building blocks --------------------------------------------------------------------------


def _amp(db: float) -> float:
    return 10 ** (db / 20)


def _time(frames: int) -> Signal:
    return np.arange(frames, dtype=np.float64) / SAMPLE_RATE


def _ms(value: float) -> int:
    return round(value * SAMPLE_RATE / 1000)


def _place(out: Signal, burst: Signal, at_seconds: float) -> None:
    """Adds `burst` into `out` (same channel layout) starting at `at_seconds`, cut at the end."""
    start = round(at_seconds * SAMPLE_RATE)
    end = min(start + burst.shape[0], out.shape[0])
    out[start:end] += burst[: end - start]


def _hit_envelope(
    hold_ms: float, sustain_db: float, sustain_ms: float, release_ms: float
) -> Signal:
    """1 ms attack, `hold_ms` at the peak, a 2 ms drop to `sustain_db`, then a linear release."""
    sustain = _amp(sustain_db)
    return np.concatenate(
        [
            np.linspace(0.0, 1.0, _ms(1.0), endpoint=False),
            np.ones(_ms(hold_ms)),
            np.linspace(1.0, sustain, _ms(2.0), endpoint=False),
            np.full(_ms(sustain_ms), sustain),
            np.linspace(sustain, 0.0, _ms(release_ms)),
        ]
    )


def _note_envelope(frames: int, *, fade_ms: float = 5.0, decay_s: float | None = None) -> Signal:
    """Linear fades at both ends, optionally with an exponential decay, so notes don't click."""
    envelope = np.ones(frames)
    fade = _ms(fade_ms)
    envelope[:fade] = np.linspace(0.0, 1.0, fade, endpoint=False)
    envelope[-fade:] = np.linspace(1.0, 0.0, fade)
    if decay_s is not None:
        envelope *= np.exp(-_time(frames) / decay_s)
    return envelope


def _band_noise(rng: np.random.Generator, frames: int, low: float, high: float | None) -> Signal:
    """White noise, band-passed (or high-passed when `high` is None), at unit RMS."""
    if high is None:
        sos = butter(4, low, "highpass", fs=SAMPLE_RATE, output="sos")  # pyright: ignore[reportUnknownVariableType]
    else:
        sos = butter(4, [low, high], "bandpass", fs=SAMPLE_RATE, output="sos")  # pyright: ignore[reportUnknownVariableType]
    filtered = sosfilt(sos, rng.standard_normal(frames))  # pyright: ignore[reportUnknownVariableType]
    noise = np.asarray(filtered, dtype=np.float64)
    return noise / np.sqrt(np.mean(noise**2))


def _harmonic_tone(freq: float, frames: int, amplitudes: dict[float, float]) -> Signal:
    """A sum of sines at `freq` times each ratio, with the given amplitudes, from phase 0."""
    t = _time(frames)
    tone = np.zeros(frames)
    for ratio, amplitude in amplitudes.items():
        if freq * ratio < SAMPLE_RATE / 2:
            tone += amplitude * np.sin(2 * np.pi * freq * ratio * t)
    return tone


def _peaking(signal: Signal, *, freq: float, q: float, gain_db: float) -> Signal:
    """An RBJ cookbook peaking EQ along axis 0. 0 dB is the identity filter."""
    a_gain = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * freq / SAMPLE_RATE
    alpha = np.sin(w0) / (2 * q)
    b = np.array([1 + alpha * a_gain, -2 * np.cos(w0), 1 - alpha * a_gain])
    a = np.array([1 + alpha / a_gain, -2 * np.cos(w0), 1 - alpha / a_gain])
    out = lfilter(b / a[0], a / a[0], signal, axis=0)  # pyright: ignore[reportUnknownVariableType]
    return np.asarray(out, dtype=np.float64)


def _static_compress(
    signal: Signal, *, threshold_below_peak_db: float, ratio: float, window_ms: float
) -> Signal:
    """A stereo-linked static compressor with makeup gain back to the input's RMS.

    The detector is the maximum of |x| over all channels within a centered window of
    `window_ms` (so it looks ahead by half the window and never misses a peak). Above the
    threshold, the gain lowers the level by (1 - 1/ratio) of the excess. The gain curve is then
    smoothed by a 1 ms one-pole so it doesn't click."""
    detector = np.max(np.abs(signal), axis=1)
    peaks = maximum_filter1d(detector, size=_ms(window_ms))  # pyright: ignore[reportUnknownVariableType]
    envelope = np.asarray(peaks, dtype=np.float64)  # pyright: ignore[reportUnknownArgumentType]
    threshold = float(np.max(detector)) * _amp(-threshold_below_peak_db)
    over = np.maximum(envelope / threshold, 1.0)
    gain = over ** (1 / ratio - 1)
    pole = np.exp(-1 / (0.001 * SAMPLE_RATE))
    smoothed, _ = lfilter([1 - pole], [1, -pole], gain, zi=[pole])  # pyright: ignore[reportUnknownVariableType]
    gain = np.asarray(smoothed, dtype=np.float64)
    out = signal * gain[:, np.newaxis]
    return out * np.sqrt(np.mean(signal**2) / np.mean(out**2))


# --- Sources ----------------------------------------------------------------------------------


def _kick(rng: np.random.Generator) -> Signal:
    envelope = _hit_envelope(hold_ms=10.0, sustain_db=-12.0, sustain_ms=150.0, release_ms=60.0)
    frames = envelope.size
    body = np.sin(2 * np.pi * 60.0 * _time(frames))
    click = _band_noise(rng, frames, 2000.0, 8000.0) * np.exp(-_time(frames) / 0.002) * 0.15
    out = np.zeros((FRAMES, 1))
    starts = [bar * _BAR + beat for bar in range(_BARS) for beat in (0.0, 1.0, 1.25)]
    for start in starts:
        level = _amp(-13.0 + rng.uniform(-1.0, 1.0))
        _place(out, (level * envelope * (body + click))[:, np.newaxis], start)
    return out


def _snare(rng: np.random.Generator) -> Signal:
    noise_env = _hit_envelope(hold_ms=8.0, sustain_db=-10.0, sustain_ms=90.0, release_ms=60.0)
    frames = noise_env.size
    body = np.sin(2 * np.pi * 200.0 * _time(frames)) * np.exp(-_time(frames) / 0.03)
    out = np.zeros((FRAMES, 1))
    for bar in range(_BARS):
        for beat in (0.5, 1.5):
            level = _amp(-26.0 + rng.uniform(-1.0, 1.0))
            noise = _band_noise(rng, frames, 1000.0, 3000.0) * noise_env
            _place(out, (level * (noise + 0.5 * body))[:, np.newaxis], bar * _BAR + beat)
    return out


def _hats(rng: np.random.Generator) -> Signal:
    envelope = _hit_envelope(hold_ms=2.0, sustain_db=-10.0, sustain_ms=25.0, release_ms=15.0)
    out = np.zeros((FRAMES, 1))
    for step in range(_BARS * 8):
        level = _amp(-30.0 + rng.uniform(-2.0, 2.0))
        burst = level * _band_noise(rng, envelope.size, 7000.0, None) * envelope
        _place(out, burst[:, np.newaxis], step * _BEAT / 2)
    return out


_BASS_NOTES = (98.0, 110.0, 130.81, 146.83)  # G2, A2, C3, D3
_BASS_HARMONICS = {0.5: _amp(-14.0), 1.0: 1.0, 2.0: _amp(-8.0), 3.0: _amp(-14.0)}


def _bass(rng: np.random.Generator) -> Signal:
    frames = round(_BAR / 2 * SAMPLE_RATE)
    envelope = _note_envelope(frames)
    out = np.zeros((FRAMES, 1))
    for i in range(_BARS * 2):
        freq = float(rng.choice(_BASS_NOTES))
        level = _amp(-23.0 + rng.uniform(-1.0, 1.0))
        note = level * envelope * _harmonic_tone(freq, frames, _BASS_HARMONICS)
        _place(out, note[:, np.newaxis], i * _BAR / 2)
    return out


_KEYS_NOTES = (392.0, 440.0, 493.88, 523.25, 587.33, 659.26)  # G4-E5
_KEYS_HARMONICS = {float(k): 1.0 / k for k in range(1, 21)}


def _keys(rng: np.random.Generator) -> Signal:
    frames = round(_BAR / 2 * SAMPLE_RATE)
    envelope = _note_envelope(frames, decay_s=0.5)
    out = np.zeros((FRAMES, 2))
    for i in range(_BARS * 2):
        chord = rng.choice(len(_KEYS_NOTES), size=3, replace=False)
        for index in chord:
            freq = _KEYS_NOTES[int(index)]
            level = _amp(-31.0 + rng.uniform(-1.0, 1.0))
            pan = rng.uniform(-0.6, 0.6)
            gains = np.array([np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)])
            note = level * envelope * _harmonic_tone(freq, frames, _KEYS_HARMONICS)
            _place(out, note[:, np.newaxis] * gains * np.sqrt(2), i * _BAR / 2)
    return out


_PAD_NOTES = (196.0, 220.0, 246.94, 261.63, 293.66, 329.63)  # G3-E4
_PAD_HARMONICS = {1.0: 1.0, 2.0: _amp(-12.0), 3.0: _amp(-20.0)}


def _pad(rng: np.random.Generator) -> Signal:
    frames = round(_BAR * SAMPLE_RATE)
    envelope = _note_envelope(frames, fade_ms=200.0)
    out = np.zeros((FRAMES, 2))
    for bar in range(_BARS):
        chord = rng.choice(len(_PAD_NOTES), size=3, replace=False)
        for index in chord:
            freq = _PAD_NOTES[int(index)]
            level = _amp(-29.0 + rng.uniform(-1.0, 1.0))
            left = _harmonic_tone(freq * 2 ** (-6 / 1200), frames, _PAD_HARMONICS)
            right = _harmonic_tone(freq * 2 ** (6 / 1200), frames, _PAD_HARMONICS)
            _place(
                out, level * envelope[:, np.newaxis] * np.stack([left, right], axis=1), bar * _BAR
            )
    for channel in range(2):
        out[:, channel] += _amp(-40.0) * _band_noise(rng, FRAMES, 150.0, 400.0)
    return out


_SOURCES: dict[str, Callable[[np.random.Generator], Signal]] = {
    "Kick": _kick,
    "Snare": _snare,
    "Hats": _hats,
    "Bass": _bass,
    "Keys": _keys,
    "Pad": _pad,
}


# --- Mixes ------------------------------------------------------------------------------------


def master(tracks: dict[str, Signal]) -> Signal:
    """The plain sum of `tracks`, mono tracks in both channels, shaped (frames, 2)."""
    out = np.zeros((FRAMES, 2))
    for track in tracks.values():
        out += track
    return out


@cache
def clean_mix(seed: int) -> Mix:
    """The clean mix of `seed`. Cached, so its arrays are read-only; faults return new ones."""
    rng = np.random.Generator(np.random.PCG64(seed))
    tracks = {name: _SOURCES[name](rng) for name in TRACK_NAMES}
    mix = Mix(tracks, master(tracks))
    for array in (*tracks.values(), mix.master):
        array.setflags(write=False)
    return mix


def reference(seed: int) -> Signal:
    """The clean arrangement rendered from `seed`: its master."""
    return clean_mix(seed).master


def _with_track(mix: Mix, name: str, track: Signal) -> Mix:
    tracks = {**mix.tracks, name: track}
    return Mix(tracks, master(tracks))


# --- Faults -----------------------------------------------------------------------------------


def bass_boost_kick_region(mix: Mix, *, gain_db: float = 6.0) -> Mix:
    """Bass boosted in the kick's region (masking: Bass+Kick, 63)."""
    return _with_track(mix, "Bass", _peaking(mix.tracks["Bass"], freq=63.0, q=0.7, gain_db=gain_db))


def squash_kick(mix: Mix) -> Mix:
    """Kick's transient squashed by a limiter (transient: Kick)."""
    squashed = _static_compress(
        mix.tracks["Kick"], threshold_below_peak_db=9.0, ratio=20.0, window_ms=20.0
    )
    return _with_track(mix, "Kick", squashed)


def compress_master(mix: Mix) -> Mix:
    """The master over-compressed (crest: Master vs the reference)."""
    compressed = _static_compress(
        mix.master, threshold_below_peak_db=18.0, ratio=4.0, window_ms=20.0
    )
    return Mix(dict(mix.tracks), compressed)


def narrow_master(mix: Mix, *, side_gain_db: float = -12.0) -> Mix:
    """The master's side lowered (stereo width: Master vs the reference)."""
    mid = (mix.master[:, 0] + mix.master[:, 1]) / 2
    side = (mix.master[:, 0] - mix.master[:, 1]) / 2 * _amp(side_gain_db)
    return Mix(dict(mix.tracks), np.stack([mid + side, mid - side], axis=1))


def flip_keys_polarity(mix: Mix) -> Mix:
    """Keys' right channel inverted (stereo correlation: Keys)."""
    flipped = mix.tracks["Keys"].copy()
    flipped[:, 1] = -flipped[:, 1]
    return _with_track(mix, "Keys", flipped)


def keys_high_mid_hump(mix: Mix, *, gain_db: float = 6.0) -> Mix:
    """Keys boosted around 4 kHz (reference delta: Master, 4000)."""
    return _with_track(
        mix, "Keys", _peaking(mix.tracks["Keys"], freq=4000.0, q=0.5, gain_db=gain_db)
    )


def hot_mix(mix: Mix, *, gain_db: float = 6.0) -> Mix:
    """Every track and the master raised (loudness: Master vs the reference)."""
    gain = _amp(gain_db)
    return Mix({n: t * gain for n, t in mix.tracks.items()}, mix.master * gain)


# --- Cases ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    """One suite case: the clean mix of `seed`, `fault` applied (None for a control), and the
    reference rendered from `reference_seed` (None for no reference)."""

    name: str
    seed: int
    fault: Fault | None
    reference_seed: int | None

    def mix(self) -> Mix:
        clean = clean_mix(self.seed)
        return clean if self.fault is None else self.fault(clean)

    def reference(self) -> Signal | None:
        return None if self.reference_seed is None else reference(self.reference_seed)


_FAULTS: tuple[Fault, ...] = (
    bass_boost_kick_region,
    squash_kick,
    compress_master,
    narrow_master,
    flip_keys_polarity,
    keys_high_mid_hump,
    hot_mix,
)

CASES: tuple[Case, ...] = (
    *(Case(f.__name__, CLEAN_SEED, f, REFERENCE_SEED) for f in _FAULTS),
    Case("clean_with_reference", CLEAN_SEED, None, REFERENCE_SEED),
    Case("clean_no_reference", CLEAN_SEED, None, None),
    Case("clean_other_seed", OTHER_SEED, None, REFERENCE_SEED),
)


# --- Writing ----------------------------------------------------------------------------------


def wav_bytes(samples: Signal) -> bytes:
    """A 32-bit float WAV (WAVE_FORMAT_IEEE_FLOAT) of `samples`, shaped (frames, channels)."""
    frames, channels = samples.shape
    data = np.ascontiguousarray(samples, dtype="<f4").tobytes()
    fmt = struct.pack(
        "<HHIIHHH", 3, channels, SAMPLE_RATE, SAMPLE_RATE * channels * 4, channels * 4, 32, 0
    )
    body = (
        b"WAVE"
        + b"fmt "
        + struct.pack("<I", len(fmt))
        + fmt
        + b"fact"
        + struct.pack("<II", 4, frames)
        + b"data"
        + struct.pack("<I", len(data))
        + data
    )
    return b"RIFF" + struct.pack("<I", len(body)) + body


@dataclass(frozen=True)
class CaseFiles:
    """The files `write_mix` wrote: tracks in the mix's order (TRACK_NAMES for a case), the master
    and the reference."""

    tracks: list[Path]
    master: Path
    reference: Path | None


def write_mix(mix: Mix, reference_audio: Signal | None, folder: Path) -> CaseFiles:
    """Writes `mix` to `folder` as one WAV per track (named by its key), Master.wav and, when
    given, reference.wav."""
    folder.mkdir(parents=True, exist_ok=True)

    def write(stem: str, samples: Signal) -> Path:
        path = folder / f"{stem}.wav"
        path.write_bytes(wav_bytes(samples))
        return path

    tracks = [write(name, track) for name, track in mix.tracks.items()]
    return CaseFiles(
        tracks=tracks,
        master=write(MASTER, mix.master),
        reference=None if reference_audio is None else write(REFERENCE, reference_audio),
    )


def write_case(name: str, out_dir: Path) -> CaseFiles:
    """Writes case `name` to `out_dir`/`name`/. Raises KeyError for an unknown case."""
    cases = {c.name: c for c in CASES}
    if name not in cases:
        raise KeyError(f"no case named {name!r}; cases: {', '.join(cases)}")
    case = cases[name]
    return write_mix(case.mix(), case.reference(), out_dir / name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Writes the synthetic-fault suite's cases as WAV files."
    )
    parser.add_argument("--out", type=Path, required=True, help="folder to write the cases into")
    parser.add_argument("cases", nargs="*", metavar="CASE", help="cases to write (default: all)")
    args = parser.parse_args(argv)
    names: list[str] = args.cases or [c.name for c in CASES]
    try:
        for name in names:
            write_case(name, args.out)
    except KeyError as error:
        print(error.args[0], file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
