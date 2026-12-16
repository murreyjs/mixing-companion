"""The report size budget (F5 goals.md Non-Functional Requirements, Decision 12): the default
report on 16 tracks plus master, with a reference and a full finding list, is at most 12 KB as
compact JSON.

The report is built with masking on (Phase 9). Masking is off in reports, and the other rules
raise only 4 findings on this set. Masking findings name two tracks and a band, the largest kind,
so 12 of them is the worst case for size."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from faults import generate as gen

from mixcompanion.report.findings import DEFAULT_CAP
from tests.faults.run import analyze_with_masking

BUDGET_BYTES = 12 * 1024
TRACKS = 16
SECONDS = 4.0
SEEDS = (gen.CLEAN_SEED, gen.OTHER_SEED, 4)
GAINS_DB = (0.0, -3.0, 2.0)
"""Per seed, so the same source sits at different levels across the set."""


def _sixteen_tracks() -> gen.Mix:
    """The suite's sources from three seeds at varied gains, cut to 4 s: the first 16 of 18."""
    frames = round(SECONDS * gen.SAMPLE_RATE)
    tracks: dict[str, gen.Signal] = {}
    for seed, gain_db in zip(SEEDS, GAINS_DB, strict=True):
        for name, track in gen.clean_mix(seed).tracks.items():
            tracks[f"{name} {seed}"] = track[:frames] * 10 ** (gain_db / 20)
    tracks = dict(list(tracks.items())[:TRACKS])
    master = np.zeros((frames, 2))
    for track in tracks.values():
        master += track
    return gen.Mix(tracks, master)


def test_sixteen_track_default_report_fits_the_budget(tmp_path: Path) -> None:
    reference = gen.reference(gen.REFERENCE_SEED)[: round(SECONDS * gen.SAMPLE_RATE)]
    files = gen.write_mix(_sixteen_tracks(), reference, tmp_path / "set")
    report = analyze_with_masking(files, snapshot=None)
    assert len(report["tracks"]) == TRACKS + 1
    assert len(report["findings"]) == DEFAULT_CAP  # the full list: the worst case for size
    size = len(json.dumps(report, separators=(",", ":"), ensure_ascii=False).encode())
    assert size <= BUDGET_BYTES, size
