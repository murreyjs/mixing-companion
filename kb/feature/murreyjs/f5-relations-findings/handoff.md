# F5 Session Handoff

**Branch:** `murreyjs/f5-relations-findings`<br>
**Last Commit:** `9ef2459` (Phase 2 checked off; this handoff commit follows it)<br>
**Worktree:** `/Users/josephmurrey/repositories/mixing-companion-2`<br>
**Date:** 2026-12-14

---

## Current Status

- Phases 1 and 2 are done, reviewed and checked off in `plan.md`.
- Phase 2 commits:
  - `101efc5`: RED, with `tests/unit/test_band_blocks.py`, `tests/unit/test_regions.py` and a gain property in `tests/properties/test_bands_properties.py`.
  - `9beca3c`: GREEN, with `band_blocks(audio) -> BandBlocks` in `measures/bands.py` and the new `measures/regions.py` (`Region`, `REGIONS`, `region_energies_db`).
  - `9ef2459`: Phase 2 success criteria checked.
- API in place for later phases:
  - `BandBlocks` has `mean_squares` (bands × blocks), `whole_file` (bands), `block_frames` and `lengths`. All values are linear mean squares, with NaN for a band without a filter.
  - `region_energies_db` takes shape (31,) or (31, blocks) and returns dB, with NaN where a region has no energy.
  - `REGIONS` edges are exact band edges. Round them only in the report.
- Two RED tests were corrected during GREEN, because they were wrong:
  - The ring-out tolerance after a 1 kHz burst is about 2%, not 0.1%.
  - Adjacent region edges are compared with `approx(rel=1e-12)`.
- Phase 3 hasn't started.

## Tests State

- Analyzer: 892 passed and 1 skipped, 98.86% coverage. `bands.py` and `regions.py` are at 100%. ruff, ruff format and pyright are clean.
- Whole-file band values are bit-identical to F4.
- Timing:
  - A first version was 18% slower, because `sosfilt` output is column-major. Blocks are now summed on the transposed view.
  - A back-to-back A/B of F4 against the new `BAND_ENERGIES.measure` on 30 s stereo shows no slowdown (best 0.930 s against 0.934 s).
  - The 16-track `MIXCOMPANION_TIMING=1` run wasn't re-measured fairly, since Live and other sessions were loading the machine.

## Pending Edits

- None. The tree is clean apart from this handoff.
- The branch has no upstream, so nothing is pushed. `git pull` fails until it's pushed with `-u`.

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 3` (fault-suite generator, `expected.json`, `snapshot.json`).
2. Phase 3 RED:
   - Generator determinism (same seed gives identical arrays, a different seed gives different ones).
   - Each fault checked in plain numpy: region boost by the set amount, the squashed kick's lower peak-to-RMS, the narrowed master's lower side energy, Keys channel negated, hot mix exactly +6 dB.
   - No track or master clips.
   - `snapshot.json` validates and `match_tracks` maps every generated file.
3. `tests/faults/generate.py` must not import analyzer code. Use region labels and edges from Decision 3, for example the kick fundamental in 63 (44.7–89.1 Hz) and the bass mainly in 125.
4. Before handing off, re-run `MIXCOMPANION_TIMING=1 uv run pytest tests/unit/test_cli.py -k time_a_16 -s --no-cov` on a quiet machine and check it's within 10% of F4's 18.2 s.
5. Phase 4 or 5: call `band_blocks` once per track and share the result. `BAND_ENERGIES.measure` discards the blocks today, so masking would filter each track twice.

## Open Questions for the Developer

- The F6 session (`mixing-companion-1`) hasn't been told yet that F5 takes mix report 0.3.0.
- The older fixtures give masking findings `band_hz` 60–120 Hz. Region 63 is 44.7–89.1 Hz (Decision 3), and only `default-summary.json` uses that. Should the rest be aligned?

## Notes

- Run commands from this worktree. Run `check-md` with `uvx --from ./leap/check-md check-md <file>`.
- A full analyzer run takes about 50 s on an idle machine, and about 3 min under load.
