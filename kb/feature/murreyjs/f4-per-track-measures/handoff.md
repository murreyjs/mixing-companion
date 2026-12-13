# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed, no upstream)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last work commit:** `1112953` doc(workflow): record stereo decisions and check off phase 6 for f4-per-track-measures
- **Base:** `main` at `7efbe61`. F3 (`murreyjs/f3-probe-raw-capture`) still hasn't merged.

## Current Status

Phases 1 to 6 are done, reviewed and checked off in `plan.md`. This session finished Phase 6 (stereo):

- `be3ffac` (RED):
  - `tests/golden/expected/stereo.json` covers `stereo_identical`, `sine_1k_m23dbfs_stereo`, `stereo_inverted` and `stereo_independent`, plus `null` for `sine_1k_0dbfs` (mono) and `silence`. No new golden audio.
  - `analyzer/tests/golden/test_stereo_golden.py`, `analyzer/tests/unit/test_stereo.py` (the 90° sine is generated in the test, not stored as a WAV) and `analyzer/tests/properties/test_stereo_properties.py`.
- `acd4259` (GREEN): `measures/stereo.py` (`STEREO` named `stereo`, `StereoResult(correlation, width)`), registered after `TRANSIENTS`.
- `1112953`: Decision 6 approved (2026-12-12) with its edge cases. `plan.md` records the Phase 6 outcome. `pink_noise_stereo_m20dbfs` isn't a stereo golden, since its correlation is about 0.04.

## Tests State

- analyzer pytest: 691 passed, 99.55% coverage (`stereo.py` 100%). ruff, ruff format and pyright (strict) are clean.
- `tests/contracts/run.sh`, `tools/check_third_party.py`, `gen_golden.py --check` and `check-md` on the feature folder pass.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks

- **Golden checksums across platforms:** they're verified on macOS only. Pushing the branch lets CI check them on Linux.
- **F3 conflicts:** expect conflicts in `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md`. Regenerate `uv.lock` with `uv lock`. F3 also adds the `mixcompanion-capture` script next to Phase 7's `mixcompanion` script.
- **Golden folder size:** 8.6 MB of the 10 MB cap. Phase 7's 16-track timing set must be generated in the test, not committed.
- **Unreviewed Decisions:** Decisions 7 and 11 to 14 (schema bump, offline track convention, snapshot hash, section, CLI shape) are still pending developer review, and they drive Phase 7.
- **Dumping the generated models:** Phase 7's risk is how nullable and optional fields dump. Use `mode="json"`, and `exclude_none` only where the schema forbids null.
- **Golden test module names:** with `--import-mode=importlib`, keep test file names distinct across folders.

## Next Actions

1. Optionally push the branch so CI checks the golden checksums on Linux.
2. Optionally have the developer review Decisions 7 and 11 to 14 before starting.
3. Run `/leap-dev Phase 7` (report builder, offline snapshot and CLI, the plan's Phase 7 section):
   - RED: unit tests for `session/offline.py` (synthetic snapshot fields, `--master`, matching exact, case-insensitive, missing and ambiguous; the snapshot validates against `snapshot.schema.json`), `session/hashing.py` (stable hash, a one-field change alters it), the section (trimming and the stderr warning past 10 ms), and `report/build.py` with `clock` and `new_id` injected. CLI tests through `main(argv)` and once as a subprocess cover a report on the golden audio that validates against `mix-report.schema.json`, all `placeholder`, `--out`, `--detail full`, `--snapshot` and `--snapshot-out`, and the error exits. Add a timing check on a generated 16-track, 30 s set that prints its time without gating on it.
   - GREEN: `session/offline.py`, `session/hashing.py`, `report/build.py` and `cli.py`, plus the `mixcompanion` script in `pyproject.toml`.
4. Then Phase 8 (docs and final check), then `/leap-finish`.
