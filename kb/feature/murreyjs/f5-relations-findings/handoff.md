# F5 Session Handoff

**Branch:** `murreyjs/f5-relations-findings`<br>
**Last Commit:** `69c4a5f` (Phase 6 checked off; this handoff commit follows it)<br>
**Worktree:** `/Users/josephmurrey/repositories/mixing-companion-2`<br>
**Date:** 2026-12-15

---

## Current Status

- Phases 1 to 6 are done, reviewed and checked off in `plan.md`.
- Phase 6 commits:
  - `f8dbdfc`: RED, with `tests/unit/test_reference.py` and reference tests in `test_rules.py`, `test_report_build.py` and `test_cli.py`.
  - `42770bb`: GREEN, with `relations/reference.py`, four reference rules, `build_report(reference=...)`, `meta.reference` and `--reference`.
  - `97a2dcf`: Phase 6 choices recorded under goals.md Decisions 10 and 11.
  - `69c4a5f`: Phase 6 success criteria checked.
- API in place for Phase 7:
  - `relations.reference`: `REFERENCE_VERSION`, `Levels(integrated_lufs, crest_db, width, region_db)`, `measure_levels(audio)`, `ReferenceSummary(path, sample_rate, levels, bands)`, `measure_reference(path)`, `ReferenceDelta`, `reference_delta(mix, reference)` (None without both loudnesses) and `set_reference_output(summary, gain_db)` for F6.
  - `rules`: `REFERENCE_DELTA = Limits(0, 3, 6)`, `LOUDNESS_REFERENCE = Limits(0, 2, 4)`, `CREST_REFERENCE = Limits(0, 2, 4)` and `WIDTH_REFERENCE = Limits(0, 0.1, 0.2)`. All four fire in either direction. `RULES` has 8 rules. `crest_target_rule` is off when a reference is set. `MixMeasures.levels` and `MeasuredSet.reference` are optional fields.
  - `build`: the mix's levels come from the master, or `measure_levels` of the summed mix, only when a reference is set. `FINDING_VERSIONS["reference_delta"]` is `REFERENCE_VERSION`.

## Tests State

- Analyzer: 1083 passed, 1 skipped and 5 xfailed, with 99.12% coverage. `relations/reference.py` is at 100%.
- ruff, ruff format, pyright strict, `uvx ruff@0.17.6 --config tools/ruff.toml` on `tools tests/e2e tests/faults`, and `tools/check_third_party.py` are clean.
- `tests/faults/test_suite.py`:
  - `_PASSING` (no mark): `squash_kick`, `compress_master`, `flip_keys_polarity`, `keys_high_mid_hump` and `hot_mix`.
  - `_NO_FINDINGS_YET` (strict xfail): `bass_boost_kick_region` and `narrow_master`.
  - `_MASKING_UNTUNED` (strict xfail): `clean_with_reference`, `clean_no_reference` and `clean_other_seed`.

## Pending Edits

- None. The tree is clean apart from this handoff.
- The branch has no upstream, so nothing is pushed and `git pull` fails until it's pushed with `-u`.

## Plan "After Phase 6" Decision Point

- The suite was run with the marks on: 5 of 7 faults already pass, so Phase 7 is mostly tuning.
- `narrow_master`: `stereo:width:3` fires at severity 0.226 (master width 0.011 vs reference 0.156, delta −0.145), just under the 0.25 threshold. That's a constant (threshold 0.1 or span 0.2), not a structural miss.
- `bass_boost_kick_region` is structural (goals.md Decision 6, Phase 5 note): Bass+Pad 250 tops it at 0.9, and Kick+Bass 63 doesn't fire at all (ratio about 0.19). The denominator counts every block where the sustained bass plays. Revisit Decision 6's ratio definition (for example, blocks where the less active track plays) before tuning constants.
- The clean mix flags Keys+Pad 500 (0.738) and Bass+Pad 250 (0.588).

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 7`.
2. Redefine the masking ratio's denominator (Decision 6), with RED tests first in `test_masking.py` and the property tests, then check the bass-boost and clean cases. Record the change and reason in Decision 6 and the `relations/masking.py` docstring.
3. Tune the width-vs-reference limits so `narrow_master` reaches 0.25 without a control going over it. Record it in Decision 11 and the `rules.py` docstring.
4. Remove the xfail marks (`_NO_FINDINGS_YET`, `_MASKING_UNTUNED` and `_PASSING`) once every case passes. If a fault can't rank top without breaking a control, stop and record an open question.
5. Add the 12 KB size test (16 tracks plus master with a reference, 4 s, compact JSON) and the key stability test (bass boost at 3, 6 and 9 dB gives the same masking key with rising severity).
6. Re-run `MIXCOMPANION_TIMING=1 uv run pytest tests/unit/test_cli.py -k time_a_16 -s --no-cov` on a quiet machine.

## Open Questions for the Developer

- The F6 session (`mixing-companion-1`) hasn't been told yet that F5 takes mix report 0.3.0, or that `set_reference_output(summary, gain_db)` needs the mix's gain. F6 decides what `set_reference` returns when the gain is undefined.
- The older fixtures give masking findings `band_hz` 60–120 Hz. Region 63 is 44.7–89.1 Hz (Decision 3), and only `default-summary.json` uses that. Should the rest be aligned?

## Notes

- Run commands from this worktree. Run `check-md` with `uvx --from ./leap/check-md check-md <file>`.
- To print a fault case's findings: `PYTHONPATH=../tests uv run python <script>` from `analyzer/`, calling `faults.generate.write_case(name, dir)` and then `mixcompanion.cli.main` with `--snapshot ../tests/faults/snapshot.json`.
