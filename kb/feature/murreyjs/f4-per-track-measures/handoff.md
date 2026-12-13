# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed, no upstream)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last work commit:** `b3b7173` doc(workflow): record report and CLI decisions and check off phase 7 for f4-per-track-measures
- **Base:** `main` at `7efbe61`. F3 (`murreyjs/f3-probe-raw-capture`) still hasn't merged.

## Current Status

Phases 1 to 7 are done, reviewed and checked off in `plan.md`. This session finished Phase 7 (report builder, offline snapshot and CLI):

- `777b0a7` (RED): `tests/unit/test_offline_snapshot.py`, `test_snapshot_hashing.py`, `test_report_build.py` and `test_cli.py`. The JSON Schema registry moved to `analyzer/tests/schemas.py` (`schema_errors`, `MIX_REPORT_ID`, `SNAPSHOT_ID`), and the F2 contract test now imports it.
- `50589be` (GREEN): `session/offline.py`, `session/hashing.py`, `report/build.py`, `cli.py`, and the `mixcompanion` script in `pyproject.toml` (installed by `uv sync`).
- `b3b7173`: the Phase 7 outcome in `plan.md`. The choices settled in Phase 7 are recorded under goals.md Decisions 11 to 14, and the 18.2 s timing under Non-Functional Requirements.

## Tests State

- analyzer pytest: 755 passed, 1 skipped (the timing check, opt-in with `MIXCOMPANION_TIMING=1`), 99.69% coverage. ruff, ruff format and pyright (strict) are clean.
- `tests/contracts/run.sh`, `tools/check_third_party.py` and `check-md` on the feature folder pass.
- `mixcompanion analyze tests/golden/audio/*.wav` exits 0 with a valid 18-track report (82 KB), all `placeholder`.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks

- **Unreviewed Decisions:** goals.md Decisions 7 and 11 to 14 are still marked pending developer review. Phase 8's last criterion checks that the Decisions hold.
- **Speed:** 18.2 s for 16 tracks of 30 s against the 10 s target (band energies about 17 s). It's recorded, not a gate.
- **Report size:** 82 KB for 18 tracks, well over §4.1's "a few KB". This is F5's open question.
- **Golden checksums across platforms:** verified on macOS only. Pushing the branch lets CI check them on Linux.
- **F3 conflicts:** expect conflicts in `analyzer/pyproject.toml` (F3 also adds a `[project.scripts]` entry, `mixcompanion-capture`), `uv.lock` and `THIRD_PARTY.md`. Regenerate `uv.lock` with `uv lock`.

## Next Actions

1. Optionally have the developer review goals.md Decisions 7 and 11 to 14.
2. Optionally push the branch so CI checks the golden checksums on Linux.
3. Run `/leap-dev Phase 8` (docs and final check, the plan's Phase 8 section):
   - Write `docs/measurements.md`: one section per measure (definition, units, version, `null` cases), the band table, and the offline convention. Link to the module docstrings.
   - Update `tests/golden/README.md`, `docs/contracts/README.md` (mix report 0.2.0 and the snapshot hash rule from `session/hashing.py`), and the analyzer README (`analyze` command and options, exit codes).
   - Add the dated F4 updates to `docs/IMPLEMENTATION.md` §2 and §6 Q19.
   - Run `check-md` on every changed Markdown file and the full local check list: pytest with coverage, ruff, pyright, `tests/contracts/run.sh`, `tools/codegen.sh --check`, `tools/check_third_party.py`, and the companion build and tests.
4. Then `/leap-finish`.
