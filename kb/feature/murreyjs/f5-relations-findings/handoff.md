# F5 Session Handoff

**Branch:** `murreyjs/f5-relations-findings`<br>
**Last Commit:** `617895e` (Phase 3 checked off; this handoff commit follows it)<br>
**Worktree:** `/Users/josephmurrey/repositories/mixing-companion-2`<br>
**Date:** 2026-12-14

---

## Current Status

- Phases 1, 2 and 3 are done, reviewed and checked off in `plan.md`.
- Phase 3 commits:
  - `af384ce`: RED, with `analyzer/tests/faults/` (`test_generator.py`, `test_fixtures.py`, `test_suite.py`), a stub `tests/faults/generate.py`, the pytest `pythonpath` and pyright `extraPaths`/`include` for `../tests`, and `tests/faults` added to the CI tools ruff step.
  - `c7018ac`: GREEN, with `tests/faults/generate.py`, `expected.json`, `snapshot.json` and `README.md`.
  - `617895e`: Phase 3 success criteria checked.
- API in place for later phases:
  - Tests import the generator as `from faults import generate as gen`.
  - `gen.CASES`: seven fault cases plus three controls. Each `Case` has `.mix()` and `.reference()`.
  - `gen.write_case(name, out_dir)` writes `<out>/<case>/{Kick..Pad,Master,reference}.wav` and returns `CaseFiles`.
  - `clean_mix(seed)` is cached and returns read-only arrays. Faults return new arrays. A fault of size 0 gives back the clean mix, for F9.
  - `test_suite.py` runs `mixcompanion analyze` with `--snapshot tests/faults/snapshot.json`, adding `--reference` when the case has one. It checks the top finding of each type against `expected.json`: `type`, `measure`, sorted track names, region via `band_hz` and the key suffix, and severity at least 0.25.
- Measured on the generated audio with the F4 measures (information only, no tuning):

| Fault | Measure | Clean | Faulted | Reference |
| --- | --- | --- | --- | --- |
| `squash_kick` | Kick transient strength | 9.0 dB | 4.3 dB | – |
| `compress_master` | master crest | 14.7 dB | 11.1 dB | 14.4 dB |
| `hot_mix` | integrated loudness | −21.0 LUFS | −15.0 LUFS | −20.8 LUFS |
| `flip_keys_polarity` | Keys correlation | 0.89 | −0.89 | – |
| `narrow_master` | master width | 0.144 | 0.011 | 0.156 |

- Developer-approved deviations: the generator uses scipy (`signal`, `ndimage`) but no analyzer code. The snapshot's Live device and parameter names are unverified (see `tests/faults/README.md`).

## Tests State

- Analyzer: 959 passed, 1 skipped and 9 xfailed, with 98.86% coverage.
  - The 9 xfails are `strict=True` in `test_suite.py`. Today they all stop at the missing `--reference` flag.
  - `clean_no_reference` passes, because there are no findings yet.
- ruff, ruff format and pyright strict are clean, and so is `uvx ruff@0.17.6 --config tools/ruff.toml` on `tools tests/e2e tests/faults`.
- The fault tests take about 27 s. The full analyzer run takes about 55 s on an idle machine.

## Pending Edits

- None. The tree is clean apart from this handoff.
- The branch has no upstream, so nothing is pushed. `git pull` fails until it's pushed with `-u`.

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 4`: the findings core (rules framework, Decision 4 keys, ranking, the cap of 12, Decision 13 rounding) and the per-track rules.
2. In Phase 4, call `band_blocks` once per track and share the result. `BAND_ENERGIES.measure` discards the blocks today, so masking would filter each track twice.
3. Phase 4 risk: once per-track rules fire, `clean_no_reference`, which isn't marked xfail, may start failing. That's a real signal, so fix it in the rule thresholds rather than marking it xfail.
4. When `--reference` lands in Phase 6, `clean_with_reference` and `clean_other_seed` should start passing. Remove their `_NO_REFERENCE_YET` mark. Leave `_NO_FINDINGS_YET` on the fault cases until Phase 7.
5. Before handing off, re-run `MIXCOMPANION_TIMING=1 uv run pytest tests/unit/test_cli.py -k time_a_16 -s --no-cov` on a quiet machine and check it's within 10% of F4's 18.2 s.

## Open Questions for the Developer

- The F6 session (`mixing-companion-1`) hasn't been told yet that F5 takes mix report 0.3.0.
- The older fixtures give masking findings `band_hz` 60–120 Hz. Region 63 is 44.7–89.1 Hz (Decision 3), and only `default-summary.json` uses that. Should the rest be aligned?
- Phase 7 risk: the master width delta after narrowing (about 0.145) only just clears Decision 11's 0.1 threshold, so severity may come out low.

## Notes

- Run commands from this worktree. Run `check-md` with `uvx --from ./leap/check-md check-md <file>`.
