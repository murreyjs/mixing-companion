# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2.5.5", "soundfile>=0.14.0"]
# ///
"""Measures the offset between two probes in a capture (F3 Phase 4 click test, goals Decision 6).

Reads the ``capture.json`` sidecar that ``mixcompanion-capture`` writes and two of its WAVs,
cross-correlates them by FFT (every channel summed), and refines the peak to a fraction of a
sample by parabolic interpolation. A positive offset means probe B is late against probe A.

Usage:
  uv run tools/measure_alignment.py CAPTURE.json [--a PROBE_ID] [--b PROBE_ID] [--tolerance N]

The probes default to the first two in the sidecar, and the tolerance to ±1 sample.
Exit status: 0 within tolerance, 1 outside it, 2 for a usage or input error.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import soundfile as sf

DEFAULT_TOLERANCE = 1.0


def measure_offset(reference: np.ndarray, other: np.ndarray) -> float:
    """Offset of ``other`` against ``reference`` in samples: ``other(t) ≈ reference(t - offset)``.

    Both are (frames,) or (frames, channels); channels are summed. Raises ValueError if either is
    silent, since there's nothing to correlate.
    """
    a = _mono(reference)
    b = _mono(other)
    if not a.any() or not b.any():
        raise ValueError("a capture is silent; nothing to correlate")
    size = 1 << (len(a) + len(b) - 1).bit_length()
    spectrum = np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size))
    circular = np.fft.irfft(spectrum, size)
    # Lags -(len(a) - 1) .. len(b) - 1, in order.
    correlation = np.concatenate((circular[size - (len(a) - 1) :], circular[: len(b)]))
    peak = int(np.argmax(correlation))
    lag = peak - (len(a) - 1)
    if 0 < peak < len(correlation) - 1:
        left, centre, right = correlation[peak - 1 : peak + 2]
        curvature = left - 2 * centre + right
        if curvature != 0:
            return lag + 0.5 * (left - right) / curvature
    return float(lag)


def _mono(audio: np.ndarray) -> np.ndarray:
    data = np.asarray(audio, dtype=np.float64)
    return data.sum(axis=1) if data.ndim == 2 else data


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("sidecar", type=Path, help="capture.json from mixcompanion-capture")
    parser.add_argument("--a", help="reference probe ID (default: the first)")
    parser.add_argument("--b", help="probe ID to measure (default: the second)")
    parser.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE, help="in samples")
    args = parser.parse_args(argv)

    sidecar = json.loads(args.sidecar.read_text())
    probes = {p["probe_instance_id"]: p for p in sidecar["probes"]}
    ids = list(probes)
    if len(ids) < 2:
        print("the capture needs at least two probes", file=sys.stderr)
        return 2
    a_id = args.a or ids[0]
    b_id = args.b or ids[1]
    for probe_id in (a_id, b_id):
        if probe_id not in probes:
            print(f"unknown probe {probe_id}", file=sys.stderr)
            return 2

    folder = args.sidecar.parent
    a, _ = sf.read(str(folder / probes[a_id]["file"]), dtype="float32", always_2d=True)
    b, _ = sf.read(str(folder / probes[b_id]["file"]), dtype="float32", always_2d=True)
    offset = measure_offset(a, b)
    within = abs(offset) <= args.tolerance
    print(
        f"{b_id} against {a_id}: {offset:+.1f} samples ({offset:+.4f}), "
        f"tolerance ±{args.tolerance:g}: {'PASS' if within else 'FAIL'}"
    )
    return 0 if within else 1


if __name__ == "__main__":
    sys.exit(main())
