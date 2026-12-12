# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-12

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed, no upstream)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last work commit:** `2adec7e` doc(workflow): check off phase 3 success criteria for f4-per-track-measures
- **Base:** `main` at `7efbe61`. F3 (`murreyjs/f3-probe-raw-capture`) still hasn't merged.

## Current Status

Phases 1 to 3 are done, reviewed and checked off in `plan.md`. This session finished Phase 3 (loudness):

- `c6b4a49` (RED):
  - New golden case `sine_1k_m23dbfs_stereo` in `tools/gen_golden.py`, for 13 cases in all (6.1 MB of audio).
  - `tests/golden/expected/loudness.json`.
  - `analyzer/tests/golden/test_loudness_{golden,ebu3341,oracle}.py`, `analyzer/tests/properties/test_loudness_properties.py` and `analyzer/tests/unit/test_loudness.py`.
  - `stereo_signals` in `strategies.py` now takes `min_seconds` and `max_seconds`.
- `47a5bde` (GREEN): `measures/loudness.py` (`LOUDNESS`, `LoudnessResult`, `k_weighting_sos`, `bilinear_k_weighting_sos`, `BS1770_48K_SOS`) is registered after `CREST`.
  - The BS.1770 table is used at 48 kHz. Other rates use the bilinear transform with libebur128's constants.
  - Energy is summed per whole 100 ms hop. Momentary blocks are 4 hops and short-term windows are 30. A series value is `None` only for exactly zero power.
- **Oracle settings, changed in GREEN and approved:** the pyloudnorm oracle uses `filter_class="DeMan"`, because the default filter is 0.02 to 0.05 dB off the BS.1770 table. Test signals are cut to whole hops, because pyloudnorm rounds in a partial last block. The test docstring records this, but `plan.md` Phase 3 doesn't mention it yet.
- **EBU 3341 cases 9 and 12** (1.34/1.66 s and 0.18/0.22 s alternations) were written from memory of the spec. Each expected −23.0 is worked out in a comment in the test.

## Tests State

- analyzer pytest: 495 passed, 99.27% coverage (`loudness.py` 100%). ruff, ruff format and pyright (strict) are clean.
- `tests/contracts/run.sh`, `tools/check_third_party.py` and `gen_golden.py --check` pass.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks

- **Golden checksums across platforms:** they're verified on macOS only. Pushing the branch lets CI check them on Linux.
- **F3 conflicts:** expect conflicts in `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md`. Regenerate `uv.lock` with `uv lock`.
- **Unreviewed Decisions:** apart from the crest consequence in Decision 4, the 14 Decisions in `goals.md` are still marked as pending developer review. Decision 2 (the band layout) matters most next, since F5 and F11 build on it.
- **Golden test module names:** with `--import-mode=importlib`, keep test file names distinct across folders.
- **pyright and scipy:** scipy has no stubs. Wrap `scipy.signal` results in `np.asarray(..., dtype=...)` and use targeted `pyright: ignore` comments, as `loudness.py` does.

## Next Actions

1. Optionally add a line to `plan.md` Phase 3 about the oracle settings (the `DeMan` filter and whole-hop signals).
2. Optionally push the branch so CI checks the golden checksums on Linux.
3. Run `/leap-dev Phase 4` (band energies, the plan's Phase 4 section):
   - RED: `tests/golden/expected/bands.json`. Sines at 63 Hz, 1 kHz and 8 kHz read −3.01 dB in their band within 0.5 dB, and at least 30 dB lower two bands away. Pink noise is flat within ±1 dB from 25 Hz to 16 kHz. White noise rises about 1 dB per band. Add golden cases for the band-center sines if none fits.
   - RED: regression goldens for pink noise and a drum-hit case, frozen only after the analytic and property tests pass.
   - RED: property tests: gain shift per band, channel swap, every band has a value at 44.1 kHz, bands above Nyquist are `None` at 32 kHz, the band count is always 31, and the 20 and 25 Hz bands are stable at 96 kHz.
   - GREEN: `measures/bands.py` (`BANDS` table, 6th-order Butterworth SOS band-pass filters cached per rate, upper edge cut to 0.999·Nyquist), registered after `LOUDNESS`.
