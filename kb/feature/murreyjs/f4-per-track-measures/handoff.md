# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-12

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed, no upstream)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last work commit:** `34d61e8` doc(workflow): check off phase 4 success criteria for f4-per-track-measures
- **Base:** `main` at `7efbe61`. F3 (`murreyjs/f3-probe-raw-capture`) still hasn't merged.

## Current Status

Phases 1 to 4 are done, reviewed and checked off in `plan.md`. This session finished Phase 4 (band energies):

- `c61a562` (RED):
  - New golden case `tones_63_1k_8k_m12dbfs` (63 Hz, 1 kHz and 8 kHz sines at −12 dBFS peak each, 2 s) through a new `tones` builder in `tools/gen_golden.py`, for 14 cases in all (6.4 MB of audio).
  - `analyzer/tests/golden/test_bands_{golden,spectra}.py`, `analyzer/tests/properties/test_bands_properties.py` and `analyzer/tests/unit/test_bands.py`.
- `458565a` (GREEN): `measures/bands.py` (`Band`, `BANDS`, `band_sos`, `BandEnergy`, `BandEnergiesResult.energy(label)`, `BAND_ENERGIES` named `bands`) is registered after `LOUDNESS`. The regression goldens for `pink_noise_stereo_m20dbfs` and `drum_hits_strong` (all 31 bands, 0.01 dB) were frozen in this commit, after the analytic and property tests passed.
- `34d61e8`: `goals.md` now records two approved changes:
  - The leading-silence property for bands checks a drop of exactly `10·log10(new length / old length)`, not "no change".
  - The speed note: bands take about 1.07 s per 30 s stereo track (about 17 s for 16 tracks, over the 10 s non-gating target). The likely fix, running low bands at a reduced rate, is left for later.
- Golden test fields for bands are ISO 266 labels ("31.5", "1000"). Spectral-shape checks (two bands away, pink flatness, white slope, 96/192 kHz low bands) live in `test_bands_spectra.py`, since the per-field harness can't compare bands with each other.

## Tests State

- analyzer pytest: 600 passed, 99.42% coverage (`bands.py` 100%). ruff, ruff format and pyright (strict) are clean.
- `tests/contracts/run.sh`, `tools/check_third_party.py` and `gen_golden.py --check` pass.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks

- **Golden checksums across platforms:** they're verified on macOS only. Pushing the branch lets CI check them on Linux.
- **F3 conflicts:** expect conflicts in `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md`. Regenerate `uv.lock` with `uv lock`.
- **Unreviewed Decisions:** apart from the crest consequence in Decision 4 and the Phase 4 changes above, the Decisions in `goals.md` are still marked as pending developer review. Decision 5 (transients) matters most next.
- **Golden test module names:** with `--import-mode=importlib`, keep test file names distinct across folders.
- **pyright and scipy:** scipy has no stubs. Wrap results in `np.asarray(..., dtype=...)` and use targeted `pyright: ignore` comments, as `loudness.py` and `bands.py` do.

## Next Actions

1. Optionally push the branch so CI checks the golden checksums on Linux.
2. Optionally have the developer review Decision 5 (transient definition) before starting.
3. Run `/leap-dev Phase 5` (transients, the plan's Phase 5 section):
   - RED: `tests/golden/expected/transients.json` for the existing `drum_hits_strong` and `drum_hits_soft` cases (onset count, onsets per second, strength in dB), plus property tests (gain and channel swap leave count and strength unchanged, silence and very short files give zero counts or `null`).
   - GREEN: `measures/transients.py` (fast and slow envelope followers on the rectified mono sum, threshold and hold-off, strength as the median first-10 ms versus sustain energy ratio), registered after `BAND_ENERGIES`. Record the final constants in the module docstring.
