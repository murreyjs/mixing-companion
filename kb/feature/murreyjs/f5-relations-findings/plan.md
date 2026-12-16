# F5 Relations, Findings and the Fault Suite Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Overview

Phase 1 lands the mix report 0.3.0 schema bump, before F6 can collide with it. Phase 2 adds per-block band energies and the octave regions. Phase 3 builds the fault-suite generator, the expected findings and the fixture snapshot, which don't depend on F4 code, so it can run in parallel with Phase 2. Phase 4 adds the findings core (rules framework, keys, ranking, cap, rounding) and the per-track rules. Phases 5 and 6 add masking and the reference. Phase 7 turns the fault suite on as regression tests, tunes the rules, and checks the size budget. Phase 8 writes the docs and runs the full check. The spec is F5 in `docs/IMPLEMENTATION.md` §3; the choices are the Decisions in [goals.md](goals.md).

**Development Approach:** TDD. Expected findings for every fault case are written in Phase 3, before any rule exists, and stay red until Phase 7. Each relation and rule gets analytic unit tests first. Thresholds are tuned only in Phase 7, against the suite, and then frozen in the docstrings and `docs/findings.md`.

**Time in Live:** none. Every phase runs offline on generated audio.

### Overall Assessment

- **Complexity:** MEDIUM to HIGH. Phases 4 and 7 carry most of the work.
- **Risk:** MEDIUM. Rule tuning may not separate every fault from every control, and a parallel schema bump in F6 could conflict.

## Phase 1: Schema bump to 0.3.0

### Goals

- The mix report is at 0.3.0 with the additive changes of goals.md Decision 2, and the generated code is regenerated (REQ-1).

### Approach

- **Fixtures first:**
  - Update `with-track-detail.json` to include `band_energies` and `region_energies` in `detail`.
  - Add a valid default-summary fixture with `band_energies: []` and a full finding list whose keys follow Decision 4.
  - Add invalid cases: `region_energies` entries missing `energy_db`, and a `detail.band_energies` entry with a string energy, each with its `cases.json` pointer.
- **Schema:** add the optional `TrackDetail.band_energies` and `TrackDetail.region_energies` (both arrays of `BandEnergy`), update the `TrackSummary.band_energies` and `Finding.measure` descriptions, and set `schema_version` 0.3.0 in the examples and the fixtures the analyzer writes. Update the schema examples so their findings use the Decision 4 key format.
- `tools/codegen.sh`, then `tools/codegen.sh --check` and `tests/contracts/run.sh`.
- Set `SCHEMA_VERSION = "0.3.0"` in `report/build.py`, and update the F4 tests that pin 0.2.0.
- Before starting, check whether F6 has merged a mix report bump. If it has, rebase and take the next minor version.

### Testing

- The new fixtures pass in Python, TypeScript and C++ through `tests/contracts/run.sh`, and the invalid ones fail at their pointers.
- Every existing analyzer and companion test passes against the regenerated types.

### Success Criteria

- [x] The mix report is at 0.3.0 with fixtures, and the codegen drift check and `tests/contracts/run.sh` pass.
- [x] Existing analyzer pytest, ruff, pyright and the companion build and tests pass.

### Explicitly Deferred

- Filling the new fields (Phases 2 and 4).

### Rationale

Schema changes regenerate code in two languages. Landing them first keeps the window for a conflict with F6 short.

### Risk

LOW to MEDIUM: the F6 conflict (see Risk Mitigation).

### Complexity

LOW.

---

## Phase 2: Per-block band energies and octave regions

### Goals

- `measures/bands.py` gives per-block band energies from the same filtering pass as the whole-file energies (REQ-2, Decision 5).
- `measures/regions.py` (or a section of `bands.py`) defines the ten octave regions and region energies (REQ-3, Decision 3).

### Approach

- Split `_energy_db` so one `sosfilt` pass per band gives the squared filtered signal. From it compute the whole-file mean square exactly as F4 does, and block mean squares on a 100 ms hop (`loudness.HOP_SECONDS`). A partial last block is kept with its true length.
- A new `band_blocks(audio) -> BandBlocks` returns a `(bands, blocks)` array of mean squares, the block length in samples, and the block lengths. `BAND_ENERGIES.measure` uses it internally, so the band filter bank runs once per track for both.
- `REGIONS`: a tuple of `Region(label, band_indices, low_hz, high_hz)`. Region energy is `10·log10(Σ band mean squares)` over the region's bands that have filters, `None` if none has or the sum is below the silence floor.
- `bands` stays at 0.1.0, since whole-file values don't change.

### Dependencies

- Phase 1 (only for the generated types used by later phases; this phase can start without it).

### Testing

- F4's band goldens and property tests pass unchanged.
- The whole-file energy equals the length-weighted mean of block energies, within 1e-9 relative.
- Unit tests for block count and partial last block, regions covering all 31 bands exactly once, region edges, a sine at a band center landing in its region, and bands above Nyquist leaving a region partly or fully `None`.
- Property: gain shifts every block and region energy by exactly g.
- Timing: the 16-track timing check (`MIXCOMPANION_TIMING=1`) isn't slower than F4's 18.2 s by more than 10%.

### Success Criteria

- [x] F4's band goldens pass unchanged and the `bands` version is still 0.1.0.
- [x] Block and region tests pass.

### Explicitly Deferred

- Running low bands at a reduced sample rate (F4's speed note). Not needed for F5.

### Rationale

Masking needs energies over time, and one filtering pass keeps the cost where F4 left it.

### Risk

LOW.

### Complexity

LOW to MEDIUM.

---

## Phase 3: Fault-suite generator, expected findings and fixture snapshot

### Goals

- A seeded generator for the clean mix, the reference, every fault case and every control (REQ-10, Decision 14).
- `tests/faults/expected.json` (REQ-11) and `tests/faults/snapshot.json` (REQ-12, Decision 15).

### Approach

- `tests/faults/generate.py`, plain numpy, no analyzer imports:
  - `clean_mix(seed) -> dict[str, ndarray]` with Kick, Snare, Hats, Bass, Keys and Pad at 48 kHz for 8 s, built from the same kinds of signals as `tools/gen_golden.py` (filtered noise, decaying sines and drum hits). Each source sits mainly in its own regions, and the kick's fundamental sits in the 63 region while the bass sits mainly in 125.
  - `reference(seed)`: the clean mix summed from a different seed.
  - Fault functions, each taking the clean tracks and returning faulted ones: `bass_boost_kick_region`, `squash_kick`, `compress_master`, `narrow_master`, `flip_keys_polarity`, `keys_high_mid_hump`, `hot_mix`. Simple DSP only (biquad peaking EQ from the RBJ formulas, a static compressor on the envelope, M/S gain, a channel flip, a gain).
  - `master(tracks)`: the sum. Faults that act on the master (`compress_master`, `narrow_master`) are applied after summing.
  - `CASES`: a table of name, builder, seeds and whether a reference is used. Controls: `clean_with_reference`, `clean_no_reference`, `clean_other_seed`.
  - `write_case(name, out_dir)`: writes the WAVs and the reference, for F6 and F10 and for `mixcompanion analyze` by hand.
- `tests/faults/expected.json`: per fault case, the finding type, track names (or `master`) and region that must rank top for its type. Per control, an empty list.
- `tests/faults/snapshot.json`: the tracks and devices of Decision 15, with positive LOM ids and real Live parameter names and ranges (EQ Eight band gains −15 to 15 dB, Compressor attack and threshold, Utility width 0–400% and so on, as the Live API reports them).
- `tests/faults/README.md`: the cases and how to regenerate or write them out.
- `analyzer/tests/faults/test_suite.py`: parametrized over `CASES`, analyzes each case and compares the findings with `expected.json`. Marked `xfail(strict=True)` until Phase 7 turns them on.

### Dependencies

- None on F4 code. Can run in parallel with Phase 2.

### Testing

- The generator is deterministic: two calls with the same seed give identical arrays, and a different seed gives different arrays.
- Each fault does what it says, checked in plain numpy: the boosted region's energy rises by the set amount, the squashed kick's peak-to-RMS drops, the narrowed master's side energy drops, the flipped Keys channel is negated, the hot mix is exactly +6 dB.
- No clip: every generated track and master peaks below 0 dBFS.
- `snapshot.json` validates against the snapshot schema, its track names match the generator's, and `match_tracks` from F4 maps every generated file onto it.

### Success Criteria

- [x] The generator, its fault functions and its determinism tests pass.
- [x] `expected.json` lists every fault class of §5 and every control.
- [x] `snapshot.json` validates and matches the generated track names.

### Explicitly Deferred

- Turning the suite on (Phase 7).
- Licensed stem sets as base material (§6 Q18; local only, never committed).

### Rationale

Writing the expected findings before the rules keeps the rules from being fit to whatever the generator happens to produce.

### Risk

MEDIUM: a fault strong enough to rank top may also be unrealistic. Fault sizes follow §5 and the PRD (a 6 dB bass boost, a kick going from about 11 dB to 4 dB of transient strength) rather than being raised until a rule fires.

### Complexity

MEDIUM.

---

## Phase 4: Findings core and per-track rules

### Goals

- `report/findings.py`: the candidate type, severity, keys, ranking, ids, cap and rounding (REQ-7, Decisions 4, 11, 12 and 13).
- `report/rules.py`: the per-track and mix rules that need no relation (transient, stereo correlation, crest vs target) (REQ-6).
- `build_report` fills `findings` and the new `measure_versions` entries (REQ-8, Decision 16).

### Approach

- `Candidate`: a frozen dataclass with type, measure, track refs, region (optional), value, comparison, unit, threshold, span and the producing measure's version. `severity()` follows Decision 11. `key()` follows Decision 4.
- `rank(candidates, cap) -> list[Finding]`: drop severity 0, sort by severity then key, assign `f1…fn`, cap, round at the boundary.
- Rules are plain functions from the measured set (track summaries, plus relations and reference when present) to candidates. A `RULES` table lists them with their thresholds in one place, so tuning in Phase 7 touches one file.
- The mix of Decision 1: the master track, or the summed tracks with their gains, measured with the same F4 measurements.
- `build_report` takes `reference=None` and `gains_db=None`, builds summaries as before, runs the rules, and writes `band_energies: []` in the summary and bands and regions in `detail` with `detail="full"`.
- Finding ids and keys must stay unique. A duplicate key is a bug and raises.

### Dependencies

- Phases 1 and 2.

### Testing

- Severity: 0 at the threshold, 1 at threshold plus span, clamped, and symmetric for negative deltas.
- Keys: the format regex, ascending LOM ids for pairs, negative offline ids, region labels, and that value and comparison don't change the key.
- Ranking: order, tie-break by key, ids in rank order, cap 12, and that the default and full views give the same ids for the same findings.
- Rounding: each field to its precision, and `delta` computed from the rounded values so `value − compare_to.value = delta` holds in the report.
- Each per-track rule fires on a synthetic summary built in the test and not on a neighbor just under its threshold.
- The CLI report on the golden audio validates against 0.3.0 with and without `--detail full`, and has `masking`, `reference_delta` and `findings` in `measure_versions`, all `placeholder`.

### Success Criteria

- [x] Findings-core unit tests pass.
- [x] Per-track rules fire and stay quiet as their unit tests state.
- [x] Reports with findings validate against the schema.

### Explicitly Deferred

- Masking and reference rules (Phases 5 and 6).
- Threshold tuning (Phase 7).

### Rationale

The framework and the simplest rules go first, so masking and the reference only add candidates.

### Risk

MEDIUM: the shape of `build_report` changes, which F6 (parallel) calls. Its signature only gains keyword arguments with defaults.

### Complexity

MEDIUM.

---

## Phase 5: Masking

### Goals

- `relations/masking.py` gives the band-overlap ratio per pair and region, and the masking rule turns it into findings (REQ-4, Decisions 6 to 8).

### Approach

- Input: per-track region energies per block (Phase 2) and an optional `gain_db` per track.
- Per pair and region: a block counts as active for a track when its energy is above the floor and the region is within the prominence window of that track's loudest region (whole-file). A block overlaps when both are active and their energies are within the level window. The ratio is overlapping blocks over blocks where either is active, or `None` when neither ever is.
- The masking rule compares the ratio with the target and names the pair and region. `measure_version` is the `masking` version.
- Vectorized over pairs with numpy, so 16 tracks (120 pairs × 10 regions × blocks) stays fast.
- Version 0.1.0.

### Dependencies

- Phases 2 and 4.

### Testing

- Analytic: two tracks with the same band-limited noise in the 63 region give a ratio of 1 there and `None` in 4000. One track against silence gives `None`. Two tracks 12 dB apart give 0.
- Properties: symmetric in the pair, a common gain on both tracks leaves the ratio unchanged above the floor, and a `gain_db` that separates them by more than the window lowers it.
- `gain_db` is applied: a track at −20 dB gain stops overlapping with a track it overlapped at 0 dB.
- Timing: masking for 16 tracks of 30 s takes under 1 s on top of the band filtering.

### Success Criteria

- [x] Masking analytic and property tests pass.
- [x] The masking rule produces correctly keyed findings.

### Explicitly Deferred

- Partial-loudness or excitation-pattern masking (§6 Q10, after listening).
- Pan (Decision 8, F8).

### Risk

MEDIUM: the prominence window and floor decide whether ordinary arrangements produce masking noise. Phase 7 tunes them against the controls.

### Complexity

MEDIUM.

---

## Phase 6: Reference

### Goals

- `relations/reference.py` measures a reference, computes the loudness-match gain and the region delta, and the reference rules use it (REQ-5, Decisions 9 and 10).
- The CLI gains `--reference PATH` (REQ-9).

### Approach

- `measure_reference(path) -> ReferenceSummary`: reads the file with `read_audio` (any rate and length), runs loudness, crest, stereo and bands, and computes region energies. The fields line up with the `set_reference` output schema, so F6 can serve it directly.
- `reference_delta(mix, reference) -> ReferenceDelta`: the loudness-match gain and per-region deltas, skipping regions that are `None` on either side.
- Rules: `reference_delta` per region, `loudness`, `crest` and `stereo` width against the reference (Decision 11). The crest target rule applies only when no reference is set.
- `meta.reference` gets `path` and `loudness_match_gain_db`.
- CLI: `--reference PATH`. A reference that can't be read is exit 1, like any other input.
- Version 0.1.0.

### Dependencies

- Phases 2 and 4.

### Testing

- A reference identical to the mix gives a gain of 0 and every delta 0. A reference scaled by g dB gives a gain of −g and the same deltas.
- A reference at 44.1 kHz against a 48 kHz mix works, and a region above the reference's Nyquist is skipped.
- A silent reference gives no reference findings, and the report says so with `meta.reference` absent and a warning on stderr.
- `measure_reference` output validates against `set-reference-output.schema.json`.
- CLI tests for `--reference`, including the unreadable file error.

### Success Criteria

- [x] Reference unit tests pass.
- [x] `--reference` works, and its report validates against the schema.

### Explicitly Deferred

- `set_reference` as an MCP tool (F6).
- A probed reference track in Live and a reference section (F8).

### Risk

LOW to MEDIUM.

### Complexity

MEDIUM.

---

## Phase 7: Fault suite on, tuning and size budget

### Goals

- Every fault case ranks top for its type and every control stays quiet (Done when 1 and 2).
- The default report meets the 12 KB budget for 16 tracks plus master (Done when 3).

### Approach

- Remove the `xfail` marks from `test_suite.py`.
- Tune the starting values in `RULES` and the masking constants until the suite passes. Record each change and the reason in goals.md Decisions 6 and 11, as F4 did for transients. A change to a fault's size in the generator needs its own reason in goals.md, never "so the rule fires".
- Check that no tuning made a constant absurd (a threshold of 0, a window wider than the range). If a fault can't rank top without breaking a control, stop and record it as an open question rather than force it.
- Add the size test: a generated 16-track set (the suite's sources at varied gains and seeds, 4 s) plus master, with a reference, analyzed to a default report, dumped compact, at most 12 KB.
- Add the key stability test: the bass boost at 3, 6 and 9 dB gives the same masking key with rising severity.
- Bump `findings` and `masking` versions only if they changed after being recorded in a committed report. Within this branch they stay 0.1.0.

### Dependencies

- Phases 3 to 6.

### Testing

- The whole fault suite, both controls and the size and key tests.
- The full analyzer suite stays green.

### Success Criteria

- [x] Every fault case passes and every control has no finding at or above 0.25. *Masking deferred: its cases are strict xfails (goals.md Decision 6 Phase 7 note, Open Questions §6 Q10).*
- [x] The 16-track default report is at most 12 KB compact and validates.
- [x] Keys are stable across fault sizes and runs.
- [x] The final constants are recorded in goals.md and the module docstrings.

### Explicitly Deferred

- Real-mix validation of the rules (needs listening or licensed stems, §6 Q18 and Q19).

### Rationale

Tuning happens once, against the whole suite, so a change for one fault can't silently break another.

### Risk

HIGH relative to the other phases: this is where the placeholder rules meet the Done-when gate. The fallbacks are in Decision Points.

### Complexity

MEDIUM to HIGH.

---

## Phase 8: Docs and final check

### Goals

- The docs in goals.md Documentation Requirements exist, and every goals.md Success Criterion holds when checked locally.

### Approach

- Write `docs/findings.md` and `tests/faults/README.md`. Update `docs/contracts/README.md` (0.3.0 and the key format), `docs/measurements.md` (per-block bands and regions, and a link to `docs/findings.md`), `docs/README.md`, the analyzer README, and add the dated F5 updates to `docs/IMPLEMENTATION.md` §4.1 and §6 Q3, Q9 and Q10.
- Run `check-md` on every changed Markdown file.
- Run the full local check list: analyzer pytest with coverage, ruff, pyright, `tests/contracts/run.sh`, `tools/codegen.sh --check`, `tools/gen_golden.py --check`, `tools/check_third_party.py`, and the companion build and tests.

### Dependencies

- Phases 1–7.

### Testing

- The full local check list above.

### Success Criteria

- [x] The docs are written and `check-md` passes on them.
- [x] Every goals.md Success Criterion holds when checked locally. *Masking parts of criteria 1 and 2 deferred (goals.md Decision 6 Phase 7 note).*

### Explicitly Deferred

- A green CI run (F1 Decision 15).

---

## Phase 9: Masking off in reports, and an owner for the follow-up

### Goals

- Reports carry no masking findings until a masking model passes the fault suite. On the clean mix the placeholder raises Keys+Pad (500) and Bass+Pad (250) at or above 0.25, and the LLM would cite those as findings (ADR-002).
- The masking follow-up has a named feature in `docs/IMPLEMENTATION.md` §3, not only an open question.

### Approach

- `report/rules.py`: take `masking_rule` out of `RULES` and into `DEFERRED_RULES`. `run_rules` takes a keyword `masking=False` that adds the deferred rule. The rule, the relation and their constants stay as they are.
- `report/build.py`: `build_report` takes `masking=False` and passes it on. `meta.measure_versions` lists `masking` only when masking ran, so a report never claims a relation it didn't use. The CLI gets no flag.
- `findings` stays 0.1.0 within this branch, as in Phase 7, since no committed report recorded the old rule set.
- Fault suite: default reports (the CLI path) must have no masking finding on any case or control. The masking expectations and the masking key-stability case build their report with `masking=True` through a helper in `tests/faults/run.py`, so they stay strict xfails that test the model.
- Docs: `docs/findings.md`, the `rules.py` and `build.py` docstrings, `tests/faults/README.md`, and dated notes in `docs/IMPLEMENTATION.md` §3 (F5 entry and a new F5b), §4.1 and §6 Q10.
- Owner: a new feature, **F5b. Masking model**, listed in §3 after F5 and due before F10, whose eval would otherwise score advice built on masking findings. Done when its masking cases pass the suite with the xfails removed and masking is back on in reports.

### Dependencies

- Phases 4, 5 and 7.

### Testing

- Unit: `run_rules` gives no masking candidate by default and gives one with `masking=True`. `build_report` gives no masking finding and no `masking` version by default, and gives both with `masking=True`.
- Fault suite: every case and control's default report has no masking finding. The masking xfails still fail for the model's reasons.
- The full analyzer suite stays green.

### Success Criteria

- [ ] Default reports carry no masking findings and no `masking` version entry, and the opt-in path still runs the rule.
- [ ] The masking suite cases and key-stability case remain strict xfails through the opt-in path.
- [ ] `docs/IMPLEMENTATION.md` names F5b as the owner, and the docs describe masking as off in reports.

### Rationale

Shipping a rule known to fire on a clean mix puts false findings in front of the LLM and into F6's validator, F9's deltas and F10's eval. Turning it off costs nothing that works today, and keeping the opt-in path keeps the suite honest about the model.

### Risk

LOW. A default-off keyword argument. F6's `build_report` calls keep working.

### Complexity

LOW.

---

## Risk Mitigation

### Parallel schema bump in F6

F6 is being planned on `murreyjs/f6-mcp-service` and may bump the mix report for `goal_targets` (§6 Q8).

#### Mitigation

Land Phase 1 first and keep it small. Before Phase 1 and before Phase 8, fetch and check whether F6 has merged a mix report change. If it has, rebase, take the next minor version, rerun `tools/codegen.sh` and never hand-merge generated files. Tell the F6 session (through the developer) that F5 takes 0.3.0.

### Rules fit to the generator

With one generator and placeholder rules, it's easy to tune until the suite passes without the rules meaning anything.

#### Mitigation

Expected findings are written in Phase 3 before any rule. Fault sizes come from §5 and the PRD. Controls include a second seed, so a rule that only works on one render fails. Every tuning change is recorded with its reason.

### Report size

At about 300 bytes per track summary, 16 tracks alone take about 5 KB, so the budget has little slack.

#### Mitigation

Rounding (Decision 13) and moving bands to `detail` (Decision 2) come first. If 12 KB still isn't met, the next step is lowering the finding cap, then dropping `short_term_lufs_max` from non-master summaries, recorded as a Decision change.

### `build_report` changes under F6

F6 calls `build_report` for `analyze_files`.

#### Mitigation

Only new keyword arguments with defaults. The F4 call shape keeps working.

## Decision Points

### After Phase 3

- If a fault can't be made unambiguous in generated audio (for example, the squashed kick also trips masking more than transient), adjust the case design and record why before writing rules.

### After Phase 6

- Run the suite once with the `xfail` marks still on and look at the ranking. If most cases already pass, Phase 7 is tuning. If several fail for structural reasons (wrong region, wrong track), revisit Decisions 3, 6 or 11 before tuning constants.

### In Phase 7

- If a fault can't rank top without a control going over 0.25, stop and record it in goals.md as an open question for the developer rather than loosening the control.

## Notes

- Phases 2 and 3 are independent. Phases 5 and 6 are independent of each other after Phase 4.
- No phase needs the developer's time in Live.
