# F5 Relations, Findings and the Fault Suite Completion Summary

**Branch:** `murreyjs/f5-relations-findings`<br>
**Base Branch:** `main`<br>
**Date:** 2026-12-16<br>
**Author:** Joseph Murrey

---

## Overview

F5 turns F4's per-track numbers into findings. Until now the report's `findings` list was empty, so the LLM had nothing to cite (ADR-002). F5 adds two relations: pairwise masking, and a loudness-matched comparison with a reference mix. It also adds a rule set that turns measurements and relations into candidate findings, plus ranking with stable finding keys and a size budget for the default report. The synthetic-fault suite generates a clean six-track mix, injects one fault per case and checks that each fault ranks top. While listening is postponed, the suite is the only quality gate (IMPLEMENTATION.md §5). F6's validator, F9's deltas and F10's eval all build on what F5 fixes here: the finding key, the octave regions, the ranking, the fault suite and the fixture snapshot.

The spec is F5 in `docs/IMPLEMENTATION.md` §3, the report contract in §4.1, the "Relations + findings" row of §5, and §6 Q3, Q9 and Q10. The choices left open are recorded as Decisions 1–16 in [goals.md](goals.md). Phases 4–9 changed or settled Decisions 1, 6, 10, 11 and 13, and the developer approved those changes, each recorded there with its date. The developer approved the other decisions as written on 2026-12-16. **Masking is deferred and off in reports by developer decision (2026-12-15 and 2026-12-16).** The masking relation and rule ship and are documented, but they can't pass the fault suite and they fire on the clean mix. So default reports don't run the rule, `masking=True` turns it on, and the suite carries the masking cases as strict xfails. `docs/IMPLEMENTATION.md` §3 adds **F5b. Masking model**, due before F10, to own the fix (see Known Limitations). Every relation and rule carries `status: placeholder`. There are no related GitHub issues.

## What Changed

### High-Level Summary

- Bumped the mix report schema to 0.3.0, additive only. Track detail gains optional `band_energies` and `region_energies`. The default summary leaves `band_energies` empty, which brings the report under budget. Fixtures came first, then the regenerated pydantic and TypeScript types.
- Extended `measures/bands.py` to give mean squares per 100 ms block from the same filtering pass, without changing any F4 golden or the `bands` version.
- Added `measures/regions.py` with the ten octave regions that findings use.
- Added `relations/masking.py` (band overlap per pair and region over time) and `relations/reference.py` (reference measures, loudness-match gain and per-region tonal delta).
- Added `report/rules.py` (finding rules and severity), `report/findings.py` (ranking, keys, ids and the cap) and `report/mix.py` (the mix that master-level rules use).
- `build_report` now fills `findings`, adds `reference_delta` and `findings` to `meta.measure_versions` (both 0.1.0, `placeholder`), sets `meta.reference` and rounds every value at the report boundary. Masking is off by default: `build_report(masking=True)` runs it and adds a `masking` entry. The CLI has no flag for it.
- `mixcompanion analyze` gained `--reference FILE`. `--detail full` adds per-track band and region energies and the uncapped finding list.
- Added the fault suite in `tests/faults/`: a seeded plain-numpy generator, `expected.json`, a fixture snapshot and a README. The tests are in `analyzer/tests/faults/`. Their helper `run.py` runs `mixcompanion analyze` on generated files, as a user would, and checks the output against the schema. `generate.py --out DIR` writes the cases as WAVs.
- Wrote `docs/findings.md`, and updated the contracts, measurements, docs and analyzer READMEs and `docs/IMPLEMENTATION.md`.

### Detailed Changes

#### Measurements and regions (`analyzer/src/mixcompanion/measures/`)

- `bands.py`: the filter bank runs once per track. Its output gives the whole-file energy, computed exactly as in F4, and the mean square per 100 ms block (Decision 5). The whole-file value equals the length-weighted mean of the block values, and a test checks this.
- `regions.py`: ten fixed regions, each three adjacent third-octave bands, named by ISO octave center from 31.5 to 16000 (Decision 3). Region energy is `10·log10` of the sum of its bands' mean squares.

#### Relations (`analyzer/src/mixcompanion/relations/`)

- `masking.py`: covers every unordered pair of non-master tracks and every region. A block overlaps when both tracks are above a −60 dBFS floor and within ±6 dB of each other. The region must also be within 12 dB of each track's loudest region. The ratio is overlapping blocks over blocks where either track is active, and it's `None` unless both tracks are active in the region. The function takes an optional `gain_db` per track (Decisions 6–8).
- `reference.py`: `measure_reference` measures a reference file at its own sample rate. The loudness-match gain is mix loudness minus reference loudness. The region delta is mix − (reference + gain), and it's skipped where either side is silent or the region is above either file's Nyquist. `set_reference_output(reference, loudness_match_gain_db)` takes the gain as an argument because the gain depends on the mix (Decisions 9 and 10).

#### Rules, findings and the report (`analyzer/src/mixcompanion/report/`)

- `rules.py`: the rules of Decision 11. `RULES` is the default set. The masking rule is in `DEFERRED_RULES` and runs only with `run_rules(masking=True)` (Phase 9). The rules cover masking, `reference_delta`, loudness, crest (against the reference, or against an 8 dB target without one), transient strength, stereo correlation, and width against the reference. Severity is `min(1, (|delta| − threshold) / span)`, and a candidate with severity 0 is dropped. Rules against a target fire only on the bad side. Rules against the reference fire in either direction. The width threshold against the reference is 0.05 (Phase 7).
- `findings.py`: findings are ranked by severity, highest first, with ties broken by key. Keys use the format `<type>:<measure>:<tracks>[:<region>]` (Decision 4) and are unique within a report. Ids run `f1…fn` in rank order. The default report keeps the top 12, and `detail=full` keeps up to 50, so a finding has the same id in both views (Decision 12).
- `mix.py`: master-level rules use the `master` track when there is one. Otherwise they use the tracks summed after their gains, and the finding lists every summed track (Decision 1).
- `build.py`: integrates the rules and the reference, fills `measure_versions` and rounds the report. `masking=True` passes through to `run_rules`, and only then does `measure_versions` list `masking`. dB and LU values round to 0.01, ratios and severity to 0.001, Hz to 0.1 and onset rate to 0.01 (Decision 13).

#### Contracts (`schemas/`)

- `mix-report.schema.json`: 0.3.0. It adds `TrackDetail.band_energies` and `region_energies`, and corrects the descriptions of `TrackSummary.band_energies`, `Finding.measure` and `Finding.measure_version` (Decision 2). `Finding.key` gets no pattern, since tightening isn't additive. Tests enforce the key format instead.
- Every mix report and MCP output fixture and both schema examples moved to 0.3.0. There are new valid (`default-summary.json`) and invalid (detail band and region energy) fixtures.
- Regenerated the pydantic model and the TypeScript types with `tools/codegen.sh`.

#### Fault suite (`tests/faults/`)

- `generate.py`: a plain-numpy module with no analyzer imports. It generates Kick, Snare, Hats, Bass, Keys and Pad, eight seconds at 48 kHz, with the master as their sum. The reference is the same arrangement rendered from another seed. There are seven fault cases and three clean controls. `write_case` and `write_mix` write WAVs, and `--out DIR` does the same from the command line (Decision 14).
- `expected.json`: the top finding each case must produce, and the 0.25 severity threshold. It was written before the rules.
- `snapshot.json`: the six tracks plus master with positive LOM ids, realistic mixers and devices that use real Live class names and parameter ranges (Decision 15). It validates against the snapshot schema.

#### Tests (`analyzer/tests/`)

- `faults/`: the suite (`test_suite.py`), the generator and fixtures, the 12 KB budget for 16 tracks plus master, and key stability across runs and fault sizes. `run.py` is the shared helper that analyzes a case through the CLI. Its `analyze_with_masking` builds the report in-process with masking on, for the masking xfails and the size budget. The suite also checks that no default report has a masking finding.
- `unit/`: regions, per-block bands, masking, reference, rules, findings, and the report-builder and CLI cases for `--reference` and `--detail full`.
- `properties/`: masking symmetry and gain behavior, and a gain shifting every block and region energy by the gain.

### New Files

- `analyzer/src/mixcompanion/measures/regions.py` - Octave regions
- `analyzer/src/mixcompanion/relations/masking.py` - Masking relation
- `analyzer/src/mixcompanion/relations/reference.py` - Reference measures, loudness match and tonal delta
- `analyzer/src/mixcompanion/report/rules.py` - Finding rules and severity
- `analyzer/src/mixcompanion/report/findings.py` - Ranking, keys, ids and cap
- `analyzer/src/mixcompanion/report/mix.py` - The mix used by master-level rules
- `analyzer/tests/faults/` (`run.py` and five test files), `analyzer/tests/properties/test_masking_properties.py`, and `test_band_blocks.py`, `test_findings.py`, `test_masking.py`, `test_reference.py`, `test_regions.py` and `test_rules.py` under `analyzer/tests/unit/` - Tests
- `tests/faults/generate.py`, `expected.json`, `snapshot.json`, `README.md` - The fault suite
- `schemas/fixtures/valid/mix-report/v0/mix-report/default-summary.json`, and `detail-band-energy-not-number.json` and `detail-region-energy-missing-energy.json` under `schemas/fixtures/invalid/mix-report/v0/mix-report/` - 0.3.0 fixtures
- `docs/findings.md` - Regions, relations, rules, keys, ranking, rounding and the size budget

### Modified Files

- `analyzer/src/mixcompanion/measures/bands.py` - Per-block mean squares from the same pass
- `analyzer/src/mixcompanion/report/build.py` - Findings, reference, measure versions and rounding
- `analyzer/src/mixcompanion/cli.py` - `--reference`
- `analyzer/pyproject.toml` - pytest `pythonpath` and pyright `include` and `extraPaths` reach `../tests/faults`
- `analyzer/src/mixcompanion/contracts/generated/...`, `companion/src/contracts/generated/...` - Regenerated for 0.3.0
- `schemas/mix-report/v0/mix-report.schema.json`, its examples, and mix report and MCP output fixtures - The 0.3.0 bump
- `analyzer/tests/unit/test_cli.py`, `test_report_build.py`, `analyzer/tests/properties/test_bands_properties.py` - New cases
- `docs/IMPLEMENTATION.md` - Dated Dec 16 F5 notes in §2, the F5 entry, the new F5b entry in §3, §4.1, and §6 Q3, Q9 and Q10
- `docs/contracts/README.md` - Mix report 0.3.0 history, "Finding keys", and a note that fixture values are illustrative
- `docs/measurements.md`, `docs/README.md`, `analyzer/README.md` - Per-block bands, links and `--reference`

### Deleted Files

- None

## Key Implementation Details

### Octave regions, not third-octave bands, in findings

A fix often moves the worst third-octave band to its neighbor. Keying findings on single bands would then change the key and break F9's matching. Regions are three bands wide, and `band_hz` on a finding is the region's outer edges.

### A frozen key that never holds a value

The key is `<type>:<measure>:<tracks>[:<region>]`, with LOM ids ascending. It holds no severity, value or comparison kind, so a fault that grows or shrinks keeps its key. Tests check this at three fault sizes for the Keys 4 kHz boost and for the narrowed master. LOM ids change when the set is reloaded, and F9 owns that gap.

### Severity as a linear ramp past a threshold

Each rule has a threshold and a span. Severity is 0 at the threshold and 1 at threshold plus span, and the suite's gate is 0.25. This keeps every rule comparable on one scale and puts every constant in one table (`docs/findings.md`). Changing a constant bumps `findings`, so F9 can tell when two reports' findings aren't comparable.

### Rounding only at the report boundary

Measurements and rules work at full precision, so goldens are unaffected. `value` and `compare_to.value` round first, and `delta` is their rounded difference, so `value − compare_to.value = delta` holds in the report.

### Masking deferred rather than tuned to the suite

In Phase 7 no denominator, level window or activity floor passed the suite at a 6 dB bass boost without also firing on the clean mix. The cause is in the signals: the boosted bass sits about 8 dB under the kick's peaks in the 63 Hz region. That's the same relation the clean Pad has to the Keys' onsets in the 500 Hz region. Tuning the generator until the rule fired would hide that, which the Assumptions rule out. The developer chose to defer masking, so the Decision 6 starting values stay and §6 Q10 carries the follow-up.

### Masking off in reports

The placeholder fires on the clean mix (Keys+Pad at 500 Hz, Bass+Pad at 250 Hz). Left on, it would put findings into every report, and the LLM would cite them. Phase 9 moved the rule out of the default set. The opt-in keeps the code exercised by the masking xfails and gives F5b a starting point. IMPLEMENTATION.md §3 names F5b as the owner, so the gap has a feature and a deadline (before F10's eval) and not only an open question.

### Architecture Changes

- New `mixcompanion.relations` package for comparisons between tracks or against a reference. Relations have entries in `meta.measure_versions` like measurements do.
- `report/` now has a rules, findings and mix layer between measurements and the report builder.
- `analyzer/pyproject.toml` puts the repository's `tests/` on the path so the analyzer tests import `faults.generate`. The generator itself stays free of analyzer imports, so F6 and F10 can call it directly.
- The mix report contract is at 0.3.0.

## Testing

### Test Coverage

Measured with `pytest --cov-branch` on 2026-12-16 (generated contract code is omitted, as in F2 and F4):

- **Line (statement) coverage:** 99.12% (1,575 of 1,589 statements)
- **Branch coverage:** 96.7% (321 of 332 branches)
- **Combined:** 98.70% (target: the Level 1 baseline of 50%)

Every F5 module is at 100% line and branch coverage. All 14 missed lines and 11 missed branches are in F3's `capture/` modules and F2's `contracts/probe_frame.py`.

### Test Strategy

- **Fault suite:** each fault case's expected finding is the highest-severity finding of its type, on the expected tracks and region, at or above 0.25. Each clean control has no finding at or above 0.25, with and without a reference. No default report, fault or control, has a masking finding.
- **Analytic cases** for masking: identical narrow-band noise overlaps fully in its region and not in a distant one, and a track against silence has no ratio. For the reference: an identical reference gives a zero delta and a gain of 0, and scaling it by g dB gives a gain of −g and the same delta.
- **Property tests:** masking is symmetric in the pair. A common gain leaves the ratio unchanged, and a separating gain lowers it. A gain shifts every block and region energy by the gain. A unit test checks that whole-file band energy equals the length-weighted mean of the block energies.
- **Keys:** a regex check on every finding in the suite, uniqueness within a report, the same keys across two runs, and the same key across three fault sizes.
- **Size budget:** a generated 16-track set plus master, with a reference and masking on to fill all 12 findings, stays at most 12 KB compact.
- **Schema:** CLI output with and without `--reference` and `--detail full` validates against 0.3.0, and the fixture snapshot validates against the snapshot schema.
- **F4 goldens:** unchanged and still passing.

### Test Results

- analyzer pytest: 1,099 collected: 1,093 passed, 1 skipped (the opt-in timing check) and 5 strict xfails (all masking, see Known Limitations), in about 170 s
- New tests added: 249 (1,099 collected against 850 on `main`)
- ruff, ruff format and pyright (strict): clean
- `uvx ruff@0.17.6 --config tools/ruff.toml` (check and format) on `tools`, `tests/e2e` and `tests/faults`: clean
- `tests/contracts/run.sh` (Python, TypeScript and C++) and `tools/codegen.sh --check`: pass
- `tools/gen_golden.py --check` and `tools/check_third_party.py`: pass
- companion build, typecheck, lint, ES5 check and tests (226 of 226): pass
- `check-md`: clean on all 39 tracked Markdown files outside `leap/`

## Documentation

### Structured API Documentation

- Each new module's docstring is the full spec for a native port (ADR-005). `regions.py`, `masking.py` and `reference.py` give their constants and `None` cases. `rules.py` lists every rule with its threshold and span, and `findings.py` gives the key format, ranking and cap.
- `build_report` (including `masking`), `run_rules` (including `masking`), `measure_reference`, `set_reference_output` and the CLI document their new arguments.

### Implementation Documentation

- `docs/findings.md`: regions, masking (and that it's off in reports), the reference, every finding rule with its constants, keys, ranking, rounding and the size budget.
- `docs/contracts/README.md`: the mix report 0.3.0 history and a "Finding keys" section.
- `docs/measurements.md`: per-block band energies.

### Source Comments

- Non-obvious choices are commented where they're made. Examples are the prominence check using whole-file energies, the Nyquist handling for regions, the either-direction reference rules and the rounding order for `delta`.

### Usage Documentation

- `analyzer/README.md`: `--reference`.
- `tests/faults/README.md`: the clean mix, each case and control, how to run and write the cases, the masking xfails, and how F6 and F10 reuse the suite.

## Permanent Documentation Assessment

### Documentation Preserved

Per `kb/leap-settings.md`, architecture decisions stay in `docs/` and not in `kb/adr/` or `kb/meta/`. What F5 decided that later features need is already in permanent docs:

- `docs/findings.md`: Decisions 3, 4, 6, 10, 11, 12, 13 and 16, with their final constants
- `docs/contracts/README.md`: the key format (Decision 4) and mix report 0.3.0 (Decision 2)
- `docs/IMPLEMENTATION.md` §3 F5b, §4.1 and §6 Q3, Q9 and Q10: the masking owner, the budget and where band data moved, gain per track, reference input, and the masking deferral with its follow-up
- `tests/faults/README.md`: the suite design (Decisions 14 and 15)

The Phase 7 investigation of why masking can't pass is summarized in IMPLEMENTATION.md §6 Q10. The full notes, with the values tried, stay in goals.md Decision 6.

## Breaking Changes

None in the contract: 0.3.0 is additive and old reports still validate. Two changes in behavior: the default report now has an empty `TrackSummary.band_energies`, and it never contains masking findings even though the schema and fixtures allow them. Per-band data is in `detail` with `--detail full` (F6's `get_report(detail=full)`). No consumer on `main` reads band energies from the summary yet.

## Migration Guide

No action is required for users.

### For Developers

1. F6 (`murreyjs/f6-mcp-service`, being built in parallel) also bumps the mix report to 0.3.0, for `meta.goal_targets`. Whichever branch merges second moves its fields to 0.4.0 and reruns `tools/codegen.sh`.
2. F6 builds the `set_reference` output itself in `service/core.py`. After the rebase it should call `set_reference_output(reference, loudness_match_gain_db)` with the mix's gain. F6 decides what to return when the gain is undefined.
3. `build_report` now takes `reference`, `gains_db` and `masking`, and F6 adds `goal_targets` on its side. Whichever branch merges second moves its goal and reference wiring onto the merged signature.
4. Masking is off in reports. `build_report(masking=True)` turns it on. F6 shouldn't expose that until F5b lands, and F6's validator tests and F10's eval shouldn't treat masking findings as ground truth.

## Known Limitations

- **Masking deferred and off in reports (Success Criteria 1 and 2, in part).** The masking relation and rule ship behind `masking=True`, but no placeholder setting passes the suite (Decision 6 Phase 7 and Phase 9 notes). Five strict xfails carry it, run through the opt-in path, and they count only an `AssertionError`:
  - `bass_boost_kick_region`: the expected Kick+Bass 63 Hz masking finding
  - `clean_with_reference`, `clean_no_reference` and `clean_other_seed`: "no masking finding at or above the threshold"
  - the masking key-stability case
- **Masking follow-up:** every other rule is checked for real on every case and control. F5b in IMPLEMENTATION.md §3 owns the follow-up (§6 Q10), due before F10. It needs a masking model that tells a sparse track under a sustained one from two sustained parts at similar levels, or a cleaner generated mix with its own reasons, or both.
- **Fault-suite speed:** `pytest tests/faults` takes about 108 s against a 60 s target (about 108–110 s across sessions). This is recorded, not a gate.
- **Older fixture band edges:** masking findings in the F2 fixtures give `band_hz` as 60–120 Hz. Only `default-summary.json` uses region 63's real edges of 44.7–89.1 Hz. Both are valid against the schema. The developer chose to leave them (2026-12-16), and `docs/contracts/README.md` now says fixture values are illustrative.
- **LOM ids across a set reload** change, so keys won't match across a reload. F9 owns this.
- **Placeholders:** every relation and rule is `status: placeholder` until listening.

## Future Work

- F5b (§6 Q10): a masking model that passes the suite, masking back on in reports, and the masking xfails turned into passing tests.
- F6: `analyze_files`, `get_report(detail=full)` and `set_reference` on top of this report, and validator tests against `tests/faults/snapshot.json`.
- F8: fader gains through `gain_db`, possibly pan, and a probed reference track.
- F9: deltas matched on the frozen key.
- F10: the advice eval over the fault-suite reports.
- After listening: `spectral_balance` findings without a reference, partial-loudness masking, per-band width and short-time correlation.

## Performance Impact

- Report size: the 16-track report fell from about 82 KB (F4, 18 tracks) to 10,215 bytes compact with 12 findings (masking on to fill them) and a reference, within the 12 KB budget.
- Analysis time: per-block bands come from the existing filtering pass, so the filter bank cost is unchanged. Masking, when turned on, adds 120 pairs × 10 regions of block comparisons for 16 tracks. Its cost wasn't measured separately, and the F4 timing check wasn't rerun on a quiet machine (`MIXCOMPANION_TIMING=1 uv run pytest tests/unit/test_cli.py -k time_a_16 -s --no-cov`).
- Impact: a large reduction in report size. The effect on analysis time hasn't been measured.

## Related Issues

- None. The spec is F5 in `docs/IMPLEMENTATION.md` §3.

## Verification Steps

1. Check out the branch: `git checkout murreyjs/f5-relations-findings`
2. Install: `cd analyzer && uv sync`
3. Run the tests: `uv run pytest`. Expect 1,093 passed, 1 skipped and 5 strict xfails, all masking.
4. Lint and type-check: `uv run ruff check . && uv run ruff format --check . && uv run pyright`
5. Check contracts and generated code: `tests/contracts/run.sh` and `tools/codegen.sh --check` from the repository root
6. Check golden audio and dependencies: `uv run python ../tools/gen_golden.py --check` and `uv run python ../tools/check_third_party.py`
7. Try it from the repository root: `uv run --project analyzer python tests/faults/generate.py --out /tmp/faults hot_mix`, then run `uv run --project analyzer mixcompanion analyze` on the written tracks with `--master` and `--reference` (see `tests/faults/README.md`)
