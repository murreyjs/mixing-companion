# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-12

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last work commit:** `08f69e3` doc(workflow): check off phase 1 success criteria for f4-per-track-measures
- **Base:** `main` at `7efbe61`. F3 (`murreyjs/f3-probe-raw-capture`) still hasn't merged.

## Current Status

Phase 1 (dependencies, schema bump and scaffolding) is done, reviewed and checked off in `plan.md`:

- `7efc75a`: numpy, scipy and soundfile (runtime) and hypothesis and pyloudnorm (dev), each with a `THIRD_PARTY.md` row.
- `e8d5b7f` (RED) and `a519e3a` (GREEN):
  - The mix report is at 0.2.0 with `transients.strength_db`.
  - `mixcompanion/audio.py` has `Audio`, `read_audio` and `read_set`.
  - `measures/base.py` has the `Measurement` protocol. `measures/__init__.py` has the `REGISTRY`, which is empty for now, and `measure_versions()`.
  - The golden harness is in `analyzer/tests/golden/`: `harness.py` and `conftest.py`.
  - The property-test helpers are in `analyzer/tests/properties/strategies.py`.
  - `tools/gen_golden.py` generates 11 seeded cases (4.8 MB) and `tests/golden/checksums.sha256`.

## How Phases 2–6 Plug In

- **Golden tests:** a test module sets `MEASURE = "<name>"` and takes a `golden: GoldenCase` argument. Use `golden.audio` and `golden.check(value)`. The expected values go in `tests/golden/expected/<name>.json`, in the format described in the docstring of `harness.py`.
- **Golden cases:** `sine_1k_0dbfs`, `sine_1k_m20dbfs`, `white_noise_m20dbfs`, `pink_noise_stereo_m20dbfs`, `silence`, `impulse`, `drum_hits_strong` (sustain −12 dB), `drum_hits_soft` (sustain −4 dB), `stereo_identical`, `stereo_inverted` and `stereo_independent`.
- **New cases:** add them to `CASES` in `tools/gen_golden.py`, then run `uv run --project analyzer python tools/gen_golden.py` and commit the audio and checksums.
- **Registering a measurement:** append it to `REGISTRY` in `measures/__init__.py`.
- **Test imports:** `tests.*` is importable because of `pythonpath = ["."]`. Ruff's `known-first-party` is set to `mixcompanion` and `tests`.

## Tests State

- analyzer pytest: 414 passed, 98.8% coverage. ruff and pyright (strict) are clean.
- `tests/contracts/run.sh` passes for Python, TypeScript and C++.
- The companion's typecheck, lint, build, ES5 check and 215 tests pass.
- `tools/tests` and `check_third_party.py` pass.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks

- **Golden checksums across platforms:** they're verified on macOS only. Linux CI may differ by one ULP (the last bit of a float) in numpy's sin or FFT. Pushing the branch lets CI check this.
- **F3 conflicts:** expect conflicts in `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md` when F3 merges. Regenerate `uv.lock` with `uv lock`, not by hand.
- **Unreviewed Decisions:** the 14 Decisions in `goals.md` are still marked as pending developer review.

## Next Actions

1. Optionally push the branch so CI checks that the golden checksums reproduce on Linux.
2. Run `/leap-dev Phase 2` (crest factor and level):
   - Write `tests/golden/expected/crest.json` with analytic values: `sine_1k_0dbfs` has a peak of 0 dBFS, an RMS of −3.01 dBFS and a crest of 3.01 dB, and `silence` gives `null`.
   - Write the crest property tests using `assert_db_shift`.
   - Then add `measures/crest.py` and register it.
