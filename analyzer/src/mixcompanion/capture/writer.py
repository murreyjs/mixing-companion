"""Writes an aligned capture to disk (F3; goals REQ-7, Decision 8).

One 32-bit float WAV per probe, named ``<probe_instance_id>.wav``, plus a JSON sidecar
(:data:`SIDECAR_NAME`). Float WAVs keep the captured samples bit for bit.

Sidecar, version 1::

    {
      "format": "mixcompanion-capture", "version": 1,
      "mode": "loop" | "span", "sample_rate": 48000.0, "start_sample": 0, "length": 96000,
      "probes": [{
        "probe_instance_id": "<uuid>", "probe_tag": 123 | null, "file": "<uuid>.wav",
        "channel_count": 2, "sample_rate": 48000.0, "start_sample": 0, "length": 96000,
        "latency_offset": 0,
        "gaps": [{"start": <song sample>, "length": <samples>}],
        "sequence_gaps": [{"expected": <sequence>, "received": <sequence>}],
        "dropped_frames": 0,
        "tempo": {"min": 120.0, "max": 120.0}
      }]
    }

``start_sample`` is the song position of the first sample. ``gaps`` were filled with silence;
``sequence_gaps`` and ``dropped_frames`` are the frames lost in transport and in the probe's ring.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from mixcompanion.capture import wav
from mixcompanion.capture.align import Alignment, Mode
from mixcompanion.capture.session import ProbeStats

__all__ = ["SIDECAR_NAME", "SIDECAR_VERSION", "ProbeStats", "write_capture"]

SIDECAR_NAME = "capture.json"
SIDECAR_VERSION = 1


def write_capture(
    out_dir: Path, alignment: Alignment, *, mode: Mode, stats: Mapping[str, ProbeStats]
) -> Path:
    """Writes the WAVs and the sidecar into ``out_dir`` (created if needed). Returns the sidecar.

    Raises ValueError when the sample rate isn't a whole number of hertz, which WAV can't store.
    """
    rate = alignment.sample_rate
    if rate != int(rate):
        raise ValueError(f"WAV needs a whole-number sample rate, got {rate}")
    out_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for probe_id, probe in alignment.probes.items():
        name = f"{probe_id}.wav"
        wav.write_float32(out_dir / name, probe.audio, int(rate))
        probe_stats = stats[probe_id]
        entries.append(
            {
                "probe_instance_id": probe_id,
                "probe_tag": probe_stats.probe_tag,
                "file": name,
                "channel_count": int(probe.audio.shape[1]),
                "sample_rate": rate,
                "start_sample": alignment.start,
                "length": alignment.length,
                "latency_offset": probe.latency_offset,
                "gaps": [{"start": g.start, "length": g.length} for g in probe.gaps],
                "sequence_gaps": [
                    {"expected": g.expected, "received": g.received}
                    for g in probe_stats.sequence_gaps
                ],
                "dropped_frames": probe_stats.dropped_frames,
                "tempo": {"min": probe.tempo_min, "max": probe.tempo_max},
            }
        )

    sidecar = {
        "format": "mixcompanion-capture",
        "version": SIDECAR_VERSION,
        "mode": mode,
        "sample_rate": rate,
        "start_sample": alignment.start,
        "length": alignment.length,
        "probes": entries,
    }
    path = out_dir / SIDECAR_NAME
    path.write_text(json.dumps(sidecar, indent=2) + "\n")
    return path
