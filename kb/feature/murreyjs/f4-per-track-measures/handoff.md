# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-12

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed, no upstream)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last work commit:** `6f34b03` doc(workflow): check off phase 2 success criteria for f4-per-track-measures
- **Base:** `main` at `7efbe61`. F3 (`murreyjs/f3-probe-raw-capture`) still hasn't merged.

## Current Status

Phases 1 and 2 are done, reviewed and checked off in `plan.md`. This session finished Phase 2 (crest factor and level):

- `e6cb043`: the developer accepted that whole-file RMS makes leading silence raise crest. Decision 4 and the time-shift property in `goals.md` now say so, and the Phase 2 goldens in `plan.md` use the existing 0 and −20 dBFS sines instead of a −6 dBFS one.
- `4d6bfb8` (RED):
  - New golden case `square_1k_0dbfs` in `tools/gen_golden.py`, for 12 cases in all.
  - `tests/golden/expected/crest.json`.
  - `analyzer/tests/golden/test_crest_golden.py`, `analyzer/tests/properties/test_crest_properties.py` and `analyzer/tests/unit/test_crest.py`.
- `73d00a2` (GREEN): `measures/crest.py` (`CREST`, `CrestResult`) is registered in `REGISTRY`. Crest is clamped at 0 to remove rounding error. A mean square that rounds to exactly 0 counts as silence, which gives `None`. The short-signal property test draws 32-bit float samples.
- **Pattern for later measures:** a frozen dataclass with `name` and `version` and a `measure(audio)` method, a module-level instance (such as `CREST`), and a frozen result dataclass whose fields are plain `float | None`. The module docstring is the spec for the native port.

## Tests State

- analyzer pytest: 439 passed, 99% coverage. ruff, ruff format and pyright (strict) are clean.
- `tests/contracts/run.sh`, `tools/check_third_party.py` and `gen_golden.py --check` pass.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks

- **Golden checksums across platforms:** they're verified on macOS only. Pushing the branch lets CI check them on Linux.
- **F3 conflicts:** expect conflicts in `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md`. Regenerate `uv.lock` with `uv lock`.
- **Unreviewed Decisions:** apart from the crest consequence in Decision 4, the 14 Decisions in `goals.md` are still marked as pending developer review.
- **Golden test module names:** with `--import-mode=importlib`, keep test file names distinct across folders (for example `test_<name>_golden.py` and `test_<name>_properties.py`).

## Next Actions

1. Optionally push the branch so CI checks the golden checksums on Linux.
2. Run `/leap-dev Phase 3` (loudness, the plan's Phase 3 section):
   - RED: `tests/golden/expected/loudness.json` (a stereo 1 kHz sine at −23 dBFS gives −23.0 LUFS ± 0.1). Add a golden case for it in `tools/gen_golden.py` if no existing case fits.
   - RED: EBU 3341 sine cases generated in the test, not committed (Decision 10), and a 997 Hz sine at 44.1 kHz for the derived coefficients.
   - RED: a pyloudnorm oracle test (within 0.05 LU at 44.1, 48 and 96 kHz) and property tests (gain shift above the gate, channel swap, `None` for silence and files under 400 ms or 3 s).
   - GREEN: `measures/loudness.py` (BS.1770-4 K-weighting with `sosfilt`, 400 ms blocks at a 100 ms hop, absolute and relative gates, momentary and short-term series, `short_term_lufs_max`), registered after `CREST`.
