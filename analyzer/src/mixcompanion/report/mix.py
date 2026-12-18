"""The summed mix, for a set without a master track (F5 goals.md Decisions 1 and 8).

This docstring is the spec for any native port (ADR-005). Each track is scaled by its gain
(`10^(gain_db/20)`) and the tracks are summed sample by sample. If every track is mono the mix is
mono; otherwise it is stereo and each mono track goes to both channels at its full level (no pan
law, since pan isn't modeled before F8). The tracks must share a sample rate and length.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from mixcompanion.audio import Audio
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Track, TrackKind


def sum_tracks(audios: Sequence[Audio], gains_db: Sequence[float]) -> Audio:
    """The sum of `audios`, each scaled by its gain in dB."""
    if not audios:
        raise ValueError("no tracks to sum")
    if len(gains_db) != len(audios):
        raise ValueError(f"{len(audios)} tracks but {len(gains_db)} gains")
    channels = max(a.channels for a in audios)
    mixed = np.zeros((audios[0].frames, channels))
    for audio, gain_db in zip(audios, gains_db, strict=True):
        mixed += audio.samples * 10 ** (gain_db / 20)
    return Audio(samples=mixed, sample_rate=audios[0].sample_rate)


def mix_audio(
    tracks: Sequence[tuple[Track, Audio]], gains_db: Mapping[int, float] | None = None
) -> Audio:
    """The mix (Decision 1): the master track's audio, or else every track summed with its gain
    (keyed by LOM id, default 0 dB). The report builder and the MCP service's `set_reference`
    both use it, so their loudness-match gains agree."""
    for track, audio in tracks:
        if track.kind is TrackKind.master:
            return audio
    gains = gains_db or {}
    return sum_tracks(
        [audio for _, audio in tracks], [gains.get(t.track_ref.lom_id, 0.0) for t, _ in tracks]
    )
