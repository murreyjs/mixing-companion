# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-12

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed, no upstream)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last work commit:** `3110f72` doc(workflow): record transient decisions and check off phase 5 for f4-per-track-measures
- **Base:** `main` at `7efbe61`. F3 (`murreyjs/f3-probe-raw-capture`) still hasn't merged.

## Current Status

Phases 1 to 5 are done, reviewed and checked off in `plan.md`. This session finished Phase 5 (transients):

- `92864e4` (RED):
  - Four new golden cases in `tools/gen_golden.py`: `drum_hits_flat_4db`, `drum_hits_flat_11db` (hits with no ramps, so the attack-to-sustain ratio is exact), `drum_hits_flam` (hits 20 ms and 80 ms apart) and `drum_pattern_noise` (stereo kick, snare and hat over −40 dBFS noise). There are 18 cases in all, and the audio is 8.6 MB of the 10 MB cap.
  - `analyzer/tests/golden/test_transients_{golden,ordering}.py`, `analyzer/tests/properties/test_transients_properties.py` and `analyzer/tests/unit/test_transients.py`.
- `4f484c0` (GREEN): `measures/transients.py` (`TRANSIENTS` named `transients`, `TransientsResult(count, rate_per_second, strength_db)`), registered after `BAND_ENERGIES`. The strength goldens for `drum_hits_strong`, `drum_hits_soft`, `drum_hits_flam` and `drum_pattern_noise` were frozen in this commit at 0.01 dB. GREEN also renamed one constant in the unit test (`FAST_MS` replaces the attack and release pair).
- `3110f72`: `goals.md` Decision 5 now records the settled constants and the rules added in Phase 5 (approved 2026-12-12). `plan.md` records the Phase 5 risk outcome.
- Final constants: linear one-pole followers, fast 1 ms and slow 15 ms. Threshold 10 dB, floor −60 dBFS (checked anywhere in the attack window), hold-off 50 ms, windows 0–10 ms and 10–60 ms. Minimum strength 2 dB, maximum 60 dB. Onsets whose sustain window runs past the end aren't counted.
- Margins: the quietest pattern hat rises about 11.7 dB, and stationary pink noise peaks at about 8.7 dB. Transients take about 0.11 s per 30-second stereo track.

## Tests State

- analyzer pytest: 664 passed, 99.52% coverage (`transients.py` 100%). ruff, ruff format and pyright (strict) are clean.
- `tests/contracts/run.sh`, `tools/check_third_party.py`, `gen_golden.py --check` and `check-md` on the feature folder pass.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks

- **Golden checksums across platforms:** they're verified on macOS only. Pushing the branch lets CI check them on Linux.
- **F3 conflicts:** expect conflicts in `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md`. Regenerate `uv.lock` with `uv lock`.
- **Golden folder size:** 8.6 MB of the 10 MB cap. Phase 6 should reuse the existing `stereo_*` cases rather than add long ones.
- **Unreviewed Decisions:** apart from Decisions 4 and 5 and the Phase 4 changes, the Decisions in `goals.md` are still marked as pending developer review. Decision 6 (stereo) matters most next.
- **Golden test module names:** with `--import-mode=importlib`, keep test file names distinct across folders.
- **pyright and scipy:** scipy has no stubs. Wrap results in `np.asarray(..., dtype=...)` and use targeted `pyright: ignore` comments, as `bands.py` and `transients.py` do.

## Next Actions

1. Optionally push the branch so CI checks the golden checksums on Linux.
2. Optionally have the developer review Decision 6 (stereo correlation and width) before starting.
3. Run `/leap-dev Phase 6` (stereo, the plan's Phase 6 section):
   - RED: `tests/golden/expected/stereo.json` for the existing `stereo_identical` (correlation 1, width 0), `stereo_inverted` (−1, 1) and `stereo_independent` (near 0, near 0.5) cases, with `null` for mono files and silence. Add property tests: gain and channel swap leave both unchanged, flipping one channel's polarity flips the sign of correlation, and leading silence leaves correlation unchanged.
   - GREEN: `measures/stereo.py` (correlation `Σ L·R / √(Σ L² · Σ R²)` with no mean removal, width `Σ S² / (Σ M² + Σ S²)`), registered after `TRANSIENTS`.
