"""Generates the golden test audio for the measurements (F4 goals.md Decision 9).

    uv run --project analyzer python tools/gen_golden.py            write tests/golden/
    uv run --project analyzer python tools/gen_golden.py --out DIR  write DIR/audio and checksums
    uv run --project analyzer python tools/gen_golden.py --check    fail if tests/golden/ differs

Every case in CASES is built in float64 from its own fixed seed (numpy PCG64), written as a
32-bit float WAV at 48 kHz, and listed in checksums.sha256. The WAV header is written here
rather than by libsndfile, so the bytes depend only on the samples. Never add third-party audio
(CLAUDE.md).

Needs numpy (the analyzer's environment). Expected values live in tests/golden/expected/.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import numpy as np

SAMPLE_RATE = 48_000
REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = REPO_ROOT / "tests" / "golden"

Builder = Callable[[np.random.Generator, int], np.ndarray]


def _db(level_db: float) -> float:
    return 10 ** (level_db / 20)


def _time(frames: int) -> np.ndarray:
    return np.arange(frames, dtype=np.float64) / SAMPLE_RATE


def _to_rms(signal: np.ndarray, rms_db: float) -> np.ndarray:
    return signal * (_db(rms_db) / np.sqrt(np.mean(signal**2)))


# --- Mono generators: (rng, frames) -> shape (frames,) ------------------------------------------


def sine(rng: np.random.Generator, frames: int, *, freq: float, peak_db: float) -> np.ndarray:
    """A sine starting at phase 0 with peak amplitude `peak_db` dBFS."""
    del rng
    return _db(peak_db) * np.sin(2 * np.pi * freq * _time(frames))


def tones(
    rng: np.random.Generator, frames: int, *, freqs: tuple[float, ...], peak_db: float
) -> np.ndarray:
    """A sum of sines, each starting at phase 0 with peak amplitude `peak_db` dBFS."""
    del rng
    t = _time(frames)
    return _db(peak_db) * np.sum([np.sin(2 * np.pi * f * t) for f in freqs], axis=0)


def square(rng: np.random.Generator, frames: int, *, freq: float, peak_db: float) -> np.ndarray:
    """A square wave at `peak_db` dBFS: +peak for the first half of each period, -peak for the
    second. `freq` must divide the sample rate into an even number of samples."""
    del rng
    period = SAMPLE_RATE / freq
    half = round(period / 2)
    if half * 2 != period:
        raise ValueError(f"{freq} Hz doesn't give an even period at {SAMPLE_RATE} Hz")
    level = _db(peak_db)
    return np.where((np.arange(frames) // half) % 2 == 0, level, -level)


def white_noise(rng: np.random.Generator, frames: int, *, rms_db: float) -> np.ndarray:
    """Gaussian white noise scaled to an RMS of exactly `rms_db` dBFS."""
    return _to_rms(rng.standard_normal(frames), rms_db)


def pink_noise(rng: np.random.Generator, frames: int, *, rms_db: float) -> np.ndarray:
    """White noise shaped by 1/sqrt(f) in the frequency domain (-3 dB per octave), no DC."""
    spectrum = np.fft.rfft(rng.standard_normal(frames))
    freqs = np.fft.rfftfreq(frames, d=1 / SAMPLE_RATE)
    shape = np.zeros_like(freqs)
    shape[1:] = 1 / np.sqrt(freqs[1:])
    return _to_rms(np.fft.irfft(spectrum * shape, n=frames), rms_db)


def silence(rng: np.random.Generator, frames: int) -> np.ndarray:
    del rng
    return np.zeros(frames)


def impulse(
    rng: np.random.Generator, frames: int, *, at_seconds: float, peak_db: float
) -> np.ndarray:
    """One sample at `peak_db` dBFS, zeros elsewhere."""
    del rng
    signal = np.zeros(frames)
    signal[round(at_seconds * SAMPLE_RATE)] = _db(peak_db)
    return signal


@dataclass(frozen=True)
class Hit:
    """The envelope of one drum hit, in ms, and its levels in dB (peak relative to full scale,
    sustain relative to the peak). The tone restarts at phase 0 on every hit."""

    tone_hz: float = 1000.0
    peak_db: float = -6.0
    sustain_db: float = -12.0
    attack_ms: float = 1.0
    hold_ms: float = 10.0
    drop_ms: float = 2.0
    sustain_ms: float = 100.0
    release_ms: float = 20.0


def _hit_envelope(hit: Hit) -> np.ndarray:
    def ms(value: float) -> int:
        return round(value * SAMPLE_RATE / 1000)

    sustain = _db(hit.sustain_db)
    return np.concatenate(
        [
            np.linspace(0.0, 1.0, ms(hit.attack_ms), endpoint=False),
            np.ones(ms(hit.hold_ms)),
            np.linspace(1.0, sustain, ms(hit.drop_ms), endpoint=False),
            np.full(ms(hit.sustain_ms), sustain),
            np.linspace(sustain, 0.0, ms(hit.release_ms)),
        ]
    )


def drum_hits(
    rng: np.random.Generator, frames: int, *, period_seconds: float, hit: Hit
) -> np.ndarray:
    """A tone burst with `hit`'s envelope every `period_seconds`, starting at 0."""
    del rng
    envelope = _hit_envelope(hit)
    burst = _db(hit.peak_db) * envelope * np.sin(2 * np.pi * hit.tone_hz * _time(len(envelope)))
    signal = np.zeros(frames)
    period = round(period_seconds * SAMPLE_RATE)
    for start in range(0, frames, period):
        end = min(start + len(burst), frames)
        signal[start:end] = burst[: end - start]
    return signal


def drum_hits_at(
    rng: np.random.Generator, frames: int, *, starts: tuple[float, ...], hit: Hit
) -> np.ndarray:
    """A tone burst with `hit`'s envelope at each start time in seconds. A later burst
    replaces whatever of an earlier one is still sounding."""
    del rng
    envelope = _hit_envelope(hit)
    burst = _db(hit.peak_db) * envelope * np.sin(2 * np.pi * hit.tone_hz * _time(len(envelope)))
    signal = np.zeros(frames)
    for seconds in starts:
        start = round(seconds * SAMPLE_RATE)
        end = min(start + len(burst), frames)
        signal[start:end] = burst[: end - start]
    return signal


def drum_pattern(
    rng: np.random.Generator,
    frames: int,
    *,
    events: tuple[tuple[float, Hit], ...],
    noise_db: float,
) -> np.ndarray:
    """Stereo: the sum of a burst per (start seconds, hit) event in both channels, plus
    independent white noise at an RMS of `noise_db` dBFS in each channel."""
    pattern = np.zeros(frames)
    for seconds, hit in events:
        envelope = _hit_envelope(hit)
        burst = _db(hit.peak_db) * envelope * np.sin(2 * np.pi * hit.tone_hz * _time(len(envelope)))
        start = round(seconds * SAMPLE_RATE)
        end = min(start + len(burst), frames)
        pattern[start:end] += burst[: end - start]
    left = pattern + white_noise(rng, frames, rms_db=noise_db)
    return np.stack([left, pattern + white_noise(rng, frames, rms_db=noise_db)], axis=1)


# Hits for the transient goldens. A "flat" hit has no attack ramp and no drop: 10 ms at the peak,
# then the sustain level, so its attack-to-sustain ratio is exactly -sustain_db.
_FLAT = Hit(attack_ms=0.0, hold_ms=10.0, drop_ms=0.0, sustain_ms=100.0, release_ms=20.0)
_KICK = Hit(tone_hz=80.0, peak_db=-6.0, sustain_db=-12.0, sustain_ms=150.0, release_ms=50.0)
_SNARE = Hit(tone_hz=200.0, peak_db=-8.0, sustain_db=-16.0)
_HAT = Hit(
    tone_hz=8000.0, peak_db=-18.0, sustain_db=-24.0, hold_ms=3.0, sustain_ms=30.0, release_ms=10.0
)
_SIXTEENTH = 0.125  # seconds at 120 BPM
_PATTERN: tuple[tuple[float, Hit], ...] = (
    *((step * _SIXTEENTH, _KICK) for step in (0, 8)),
    *((step * _SIXTEENTH, _SNARE) for step in (4, 12)),
    *((step * _SIXTEENTH, _HAT) for step in (2, 6, 10, 14)),
)


# --- Channel layouts: (rng, frames) -> shape (frames, channels) ---------------------------------

Mono = Callable[[np.random.Generator, int], np.ndarray]


def mono(build: Mono) -> Builder:
    return lambda rng, frames: build(rng, frames)[:, np.newaxis]


def dual_mono(build: Mono) -> Builder:
    """The same signal in both channels."""

    def make(rng: np.random.Generator, frames: int) -> np.ndarray:
        signal = build(rng, frames)
        return np.stack([signal, signal], axis=1)

    return make


def inverted(build: Mono) -> Builder:
    """The right channel is the left channel with its polarity inverted."""

    def make(rng: np.random.Generator, frames: int) -> np.ndarray:
        signal = build(rng, frames)
        return np.stack([signal, -signal], axis=1)

    return make


def independent(build: Mono) -> Builder:
    """Two independent draws of the same generator, left then right."""

    def make(rng: np.random.Generator, frames: int) -> np.ndarray:
        left = build(rng, frames)
        return np.stack([left, build(rng, frames)], axis=1)

    return make


# --- Cases -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    name: str
    seed: int
    seconds: float
    build: Builder

    def samples(self) -> np.ndarray:
        rng = np.random.Generator(np.random.PCG64(self.seed))
        return self.build(rng, round(self.seconds * SAMPLE_RATE))


CASES: tuple[Case, ...] = (
    Case("sine_1k_0dbfs", 1, 2.0, mono(partial(sine, freq=1000.0, peak_db=0.0))),
    Case("sine_1k_m20dbfs", 2, 2.0, mono(partial(sine, freq=1000.0, peak_db=-20.0))),
    Case(
        "sine_1k_m23dbfs_stereo",
        13,
        3.0,
        dual_mono(partial(sine, freq=1000.0, peak_db=-23.0)),
    ),
    Case(
        "tones_63_1k_8k_m12dbfs",
        14,
        2.0,
        mono(partial(tones, freqs=(63.0, 1000.0, 8000.0), peak_db=-12.0)),
    ),
    Case("square_1k_0dbfs", 12, 1.0, mono(partial(square, freq=1000.0, peak_db=0.0))),
    Case("white_noise_m20dbfs", 3, 2.0, mono(partial(white_noise, rms_db=-20.0))),
    Case("pink_noise_stereo_m20dbfs", 4, 3.0, independent(partial(pink_noise, rms_db=-20.0))),
    Case("silence", 5, 1.0, mono(silence)),
    Case("impulse", 6, 1.0, mono(partial(impulse, at_seconds=0.5, peak_db=-6.0))),
    Case(
        "drum_hits_strong",
        7,
        3.0,
        mono(partial(drum_hits, period_seconds=0.5, hit=Hit(sustain_db=-12.0))),
    ),
    Case(
        "drum_hits_soft",
        8,
        3.0,
        mono(partial(drum_hits, period_seconds=0.5, hit=Hit(sustain_db=-4.0))),
    ),
    Case("stereo_identical", 9, 1.0, dual_mono(partial(white_noise, rms_db=-20.0))),
    Case("stereo_inverted", 10, 1.0, inverted(partial(white_noise, rms_db=-20.0))),
    Case("stereo_independent", 11, 1.0, independent(partial(white_noise, rms_db=-20.0))),
    Case(
        "drum_hits_flat_4db",
        15,
        2.0,
        mono(partial(drum_hits, period_seconds=0.5, hit=replace(_FLAT, sustain_db=-4.0))),
    ),
    Case(
        "drum_hits_flat_11db",
        16,
        4.0,
        mono(partial(drum_hits, period_seconds=0.5, hit=replace(_FLAT, sustain_db=-11.0))),
    ),
    Case(
        "drum_hits_flam",
        17,
        2.0,
        mono(
            partial(
                drum_hits_at,
                starts=(0.25, 0.27, 1.0, 1.08),
                hit=Hit(sustain_db=-20.0),
            )
        ),
    ),
    Case("drum_pattern_noise", 18, 2.0, partial(drum_pattern, events=_PATTERN, noise_db=-40.0)),
)


# --- Output ------------------------------------------------------------------------------------


def wav_bytes(samples: np.ndarray) -> bytes:
    """A WAVE_FORMAT_IEEE_FLOAT (32-bit) file: RIFF, fmt (18 bytes), fact, data."""
    frames, channels = samples.shape
    data = np.ascontiguousarray(samples, dtype="<f4").tobytes()
    block_align = 4 * channels
    fmt = struct.pack(
        "<HHIIHHH", 3, channels, SAMPLE_RATE, SAMPLE_RATE * block_align, block_align, 32, 0
    )
    chunks = (
        b"fmt " + struct.pack("<I", len(fmt)) + fmt,
        b"fact" + struct.pack("<II", 4, frames),
        b"data" + struct.pack("<I", len(data)) + data,
    )
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def write(out: Path) -> None:
    """Writes out/audio/<case>.wav for every case and out/checksums.sha256."""
    audio_dir = out / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    names = {f"{case.name}.wav" for case in CASES}
    for stale in audio_dir.glob("*.wav"):
        if stale.name not in names:
            stale.unlink()
    lines: list[str] = []
    for case in sorted(CASES, key=lambda c: c.name):
        samples = case.samples()
        if not np.all(np.isfinite(samples)) or np.max(np.abs(samples)) > 1.0:
            raise ValueError(f"{case.name}: samples must be finite and within full scale")
        content = wav_bytes(samples)
        (audio_dir / f"{case.name}.wav").write_bytes(content)
        lines.append(f"{hashlib.sha256(content).hexdigest()}  audio/{case.name}.wav\n")
    # Bytes, not write_text: text mode would write CRLF on Windows, but .gitattributes checks
    # this file out with LF everywhere.
    (out / "checksums.sha256").write_bytes("".join(lines).encode("utf-8"))


def _snapshot(folder: Path) -> dict[str, bytes]:
    files = [folder / "checksums.sha256", *sorted((folder / "audio").glob("*.wav"))]
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in files if p.is_file()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--out", type=Path, help="write here instead of tests/golden/")
    group.add_argument("--check", action="store_true", help="compare with tests/golden/")
    args = parser.parse_args(argv)

    if not args.check:
        out = args.out or GOLDEN_DIR
        write(out)
        print(f"Wrote {len(CASES)} golden cases to {out}.")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        write(Path(tmp))
        fresh = _snapshot(Path(tmp))
    committed = _snapshot(GOLDEN_DIR)
    differ = sorted(
        name for name in fresh.keys() | committed.keys() if fresh.get(name) != committed.get(name)
    )
    if differ:
        print(
            "Golden audio is stale. Run tools/gen_golden.py and commit the result:",
            file=sys.stderr,
        )
        for name in differ:
            print(f"  {name}", file=sys.stderr)
        return 1
    print("Golden audio is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
