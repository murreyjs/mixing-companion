# F5 Relations, Findings and the Fault Suite Goals

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Quick Summary

F5 turns F4's per-track numbers into findings. It adds pairwise masking, a loudness-matched reference delta, rules that raise findings, ranking with stable finding keys, and a size budget for the default report. It also adds the synthetic-fault suite: a generated clean mix, one injected fault per case, and regression tests that check each fault comes out as the top finding of its type on the right track and band.

## Executive Summary

Until F5 the report's `findings` list is empty, so there is nothing for the LLM to cite (ADR-002). F5 fills it. Every later feature depends on this: F6's validator checks citations against these findings, F9 matches deltas on the finding `key` that F5 freezes, and F10 runs Claude over the fault-suite reports. With the listening experiment postponed, every relation and finding rule is a placeholder, and the fault suite plus clean controls are the only quality gate (IMPLEMENTATION.md §5).

**Spec:** the goal and "Done when" of [F5 in `docs/IMPLEMENTATION.md` §3](../../../../docs/IMPLEMENTATION.md#f5-relations-findings-and-the-fault-suite), the report contract in §4.1, the "Relations + findings" row of §5, and §6 Q3, Q9 and Q10. The F5 notes in `kb/start-feature.md` Appendix B are addressed in the Decisions. This file doesn't repeat those; on any conflict, `docs/IMPLEMENTATION.md` wins.

**Usable:** `mixcompanion analyze` (optionally with `--reference`) prints a report with ranked, citable findings that stays within the size budget.

## Risk and Complexity Assessment

**Overall Risk:** MEDIUM

- No standard defines masking, finding thresholds or severity. The definitions here are placeholders, tuned only against generated audio, so they can pass the suite and still say little about real mixes. The fault suite is designed to make each fault unambiguous and the controls realistic, not to prove the rules are right.
- The finding `key` format is frozen here and F9 depends on it. A bad choice is expensive to change later (Decision 4).
- F6 is being planned in parallel (`murreyjs/f6-mcp-service`) and may also bump the mix report schema (§6 Q8 `goal_targets`). Two branches bumping to 0.3.0 and regenerating the same code would conflict (see Risk Mitigation in the plan).
- The F4 report is 82 KB for 18 tracks against §4.1's "a few KB". Getting under budget means moving per-band data out of the default summary.

**Overall Complexity:** MEDIUM to HIGH

- Two relations, a rule set, ranking, a reference path, a schema bump and a generator with ten or more cases. Each piece is small; tuning the rules so every fault ranks top while every control stays quiet is the hard part.

## Objectives

1. Meet the F5 "Done when" in §3.
2. Freeze the finding `key` format, the octave regions findings use, and the ranking rules, precisely enough that F9 can match deltas and F10 can score advice on them.
3. Ship a fault suite and a fixture snapshot that F6's validator tests and F10's eval reuse unchanged.

## Requirements

### Functional Requirements

- REQ-1: **Schema change.** The mix report goes to 0.3.0 with additive changes only (Decision 2), fixtures first and then `tools/codegen.sh`, landed in the first phase.
- REQ-2: **Per-block band energies.** `measures/bands.py` gives band energies per block as well as for the whole file, from one filtering pass, without changing any F4 golden value or the `bands` version (Decision 5).
- REQ-3: **Octave regions.** A fixed table of ten octave regions built from `BANDS` (Decision 3). Band findings and the default summary use regions, never single third-octave bands.
- REQ-4: **Masking** (`relations/masking.py`): for every pair of non-master tracks and every region, a band-overlap ratio over time (Decision 6). It takes an optional gain in dB per track (Decision 8).
- REQ-5: **Reference** (`relations/reference.py`): measures a reference file (loudness, crest, width, correlation, band and region energies), computes the loudness-match gain against the mix, and gives the region-by-region tonal delta (Decisions 9 and 10). The reference may have a different sample rate and length from the tracks.
- REQ-6: **Finding rules** (`report/rules.py`): the rule set of Decision 11 turns track summaries, masking and the reference delta into candidate findings. Each finding has `type`, `tracks`, `band_hz` where it applies, `measure`, `value`, `compare_to`, `delta`, `unit`, `severity` and `measure_version`.
- REQ-7: **Ranking, keys and ids** (`report/findings.py`): candidates are ranked by severity, given stable keys (Decision 4) and report-local ids `f1…fn` in rank order, and capped (Decision 12). Keys are unique within a report.
- REQ-8: **Report integration.** `build_report` fills `findings`, adds the relation and rule-set entries to `meta.measure_versions` (all `placeholder`), sets `meta.reference` when a reference is used, and rounds output values (Decision 13).
- REQ-9: **CLI.** `mixcompanion analyze` gains `--reference PATH`. `--detail full` adds per-track band and region energies and the uncapped finding list.
- REQ-10: **Fault-suite generator** (`tests/faults/`): a seeded generator for a clean multitrack mix, a separate reference render, and one case per fault class of §5, plus clean controls (Decision 14). It doesn't import analyzer measurement code.
- REQ-11: **Expected findings.** `tests/faults/expected.json` states, per case, the finding type, track names and region that must rank top, written before the rules (TDD).
- REQ-12: **Fixture snapshot.** `tests/faults/snapshot.json`: a snapshot whose track names match the generator's tracks, with realistic devices and parameters on each, that validates against the snapshot schema (Decision 15).

### Non-Functional Requirements

- Deterministic: the same files, reference and arguments give the same findings, keys, ids and severities.
- The default report for a 16-track set plus master, with a reference and a full finding list, is at most 12 KB as compact JSON (Decision 12).
- Every relation and rule is documented precisely enough to port, in its module docstring and in `docs/findings.md` (ADR-005).
- The fault-suite tests run in under 60 s on the developer's Mac. A slower run is recorded, not a gate.
- pyright strict and ruff pass on all new code. No new runtime dependencies.

### Testing Requirements

- Level 1 coverage baseline from `kb/leap-settings.md`. Every new module has unit tests.
- **Fault suite** (§5), as pytest regression tests:
  - each fault case's expected finding is the highest-severity finding of its type, on the expected track(s) and region, with severity at or above the threshold of Decision 11
  - each clean control has no finding at or above that threshold, with and without a reference
- **Masking:** analytic cases (two tracks with the same narrow-band noise overlap fully in its region and not in a distant one; a track against silence never overlaps), and properties (symmetric in the pair; a common gain on both tracks leaves the ratio unchanged; a gain that separates the tracks by more than the level window lowers it).
- **Reference:** a reference identical to the mix gives a zero tonal delta and a loudness-match gain of 0; scaling the reference by g dB gives a gain of −g and the same tonal delta.
- **Keys:** the format of Decision 4 (a regex test on every finding in the suite), uniqueness within a report, and stability: two runs on the same files give the same keys, and a fault whose size changes keeps its key.
- **Per-block bands:** F4's band goldens still pass, and the whole-file energy equals the length-weighted mean of the block energies.
- **Size budget:** a generated 16-track set plus master, with a reference, gives a default report of at most 12 KB compact.
- **Schema:** CLI output, with and without `--reference` and `--detail full`, validates against the 0.3.0 schema with the F2 registry. The fixture snapshot validates against the snapshot schema.

### Documentation Requirements

- `docs/findings.md` (new): masking, the reference delta, the octave regions, every finding rule with its threshold and severity scale, the key format, ranking and the size budget.
- `docs/contracts/README.md`: mix report 0.3.0 history and the finding key format.
- `tests/faults/README.md`: the clean mix, each fault case and control, how to run the generator, and how F6 and F10 reuse the suite.
- `docs/IMPLEMENTATION.md`: dated F5 updates in §4.1 (budget and where band data moved), §6 Q3 (gain per track), §6 Q9 (reference input) and §6 Q10 (masking placeholder).
- Analyzer README: `--reference`.

## Success Criteria

- [x] Every fault class in §5 is the top-ranked finding of its type on the right track(s) and region, at or above the severity threshold. *Partly met: masking deferred and off in reports, owned by F5b (Decision 6 Phase 7 and Phase 9 notes).*
- [x] Every clean control has no finding at or above the severity threshold, with and without a reference. *Partly met: masking deferred and off in reports, owned by F5b (Decision 6 Phase 7 and Phase 9 notes).*
- [x] The default report for a 16-track set plus master is at most 12 KB as compact JSON, and validates against the schema.
- [x] Finding keys follow Decision 4, are unique per report and are the same across runs.
- [x] F4's goldens still pass unchanged.
- [x] `tests/contracts/run.sh` and the codegen drift check pass after the schema bump, and the fixture snapshot validates.
- [x] analyzer pytest (coverage at or above the baseline), ruff, pyright and `tools/check_third_party.py` pass.
- [x] The Decisions below hold, or any change is recorded here.

## Decisions

The developer pre-approved this plan's gates and left open choices to the agent on 2026-12-13.

1. **Scope of "the mix":** the reference delta and every master-level rule use the `master` track when the set has one. Without one, the analyzer sums the tracks (after their per-track gains) into a mix and uses that, but reports no `master` track for it. *(agent's judgement, pending developer review)*
   - *Phase 4 (developer-approved, 2026-12-14):* a finding on a summed mix names every summed track, so its key lists all their LOM ids (`crest:crest_db:-2+-1`). `build_report`'s `gains_db` is keyed by LOM id.
2. **Schema bump to 0.3.0, additive only:** §4 says only additive changes are minor, so nothing required is removed.
   - `TrackDetail.band_energies` (optional): the 31-band energies. `TrackDetail.region_energies` (optional): the ten region energies.
   - `TrackSummary.band_energies` stays required, but its description says it's empty in the default report and filled with `get_report(detail=full)`. This is the change that brings the report under budget (82 KB to about 10 KB for 16 tracks).
   - `Finding.measure`'s description is corrected to match the F2 fixtures: it names the quantity (`crest_db`, `band_overlap`, `energy_db`), and `measure_version` is the version of the measurement or relation that produced it.
   - No pattern is added to `Finding.key`, since tightening isn't additive. The key format is enforced by tests and documented in `docs/contracts/README.md`.
   - Fixtures first, then the schema, then `tools/codegen.sh`, in Phase 1. *(agent's judgement, developer-approved 2026-12-16)*
3. **Octave regions:** ten fixed regions, each three adjacent third-octave bands from `BANDS`, named by their ISO octave center: 31.5 (25–40 plus the 20 Hz band), 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000 (12.5k–20k). Region energy is `10·log10` of the sum of its bands' mean squares. Findings use regions rather than single third-octave bands because a fix often moves the worst third-octave band to its neighbor, which would change the key and break F9's matching. `band_hz` on a finding is the region's outer edges. *(agent's judgement, developer-approved 2026-12-16)*
4. **Finding key format (frozen for F9):** `<type>:<measure>:<tracks>[:<region>]`.
   - `<tracks>` is the `lom_id` of each track in the finding, ascending, joined by `+` (`22+23`). LOM ids are unique and survive renames within a session. Offline ids are the synthetic negative ids of F4 Decision 11, stable for the same files in the same order.
   - `<region>` is the octave region label (`63`, `4000`), present only for band findings.
   - Examples: `masking:band_overlap:22+23:63`, `crest:crest_db:3`, `reference_delta:energy_db:3:4000`, `stereo:correlation:-2`.
   - A key never contains the severity, value or comparison kind, so a fault that grows or shrinks keeps its key.
   - Known gap: LOM ids change when the set is reloaded, so a re-measure across a reload won't match by key. F9 owns that case (it can fall back on `index` and `name`). *(agent's judgement, developer-approved 2026-12-16)*
5. **Per-block band energies:** the filter bank runs once per track. Its output gives both the whole-file energy (unchanged from F4) and mean squares per 100 ms block, the loudness hop. The whole-file value is computed exactly as in F4, so no golden or version changes. Per-block values are the input to masking and become F11's feature-frame layout. *(agent's judgement, developer-approved 2026-12-16)*
6. **Masking placeholder (§6 Q10):** band-energy overlap over time, per pair of non-master tracks and per region. A block overlaps when both tracks' region energy is above an activity floor and within a level window of each other. The ratio is overlapping blocks over blocks where either track is active in the region. The finding value is that ratio (`band_overlap`, unit `ratio`), compared to a target. Starting values: 100 ms blocks, a −60 dBFS floor, a ±6 dB window and a target of 0.4, plus a prominence check that the region is within 12 dB of each track's loudest region, so quiet spill doesn't count. They're tuned against the fault suite and then fixed in the module docstring, like F4 Decision 5. A partial-loudness model waits for listening. *(agent's judgement, pending developer review)*
   - *Phase 5 (developer-approved, 2026-12-14):* the ratio is None unless both tracks are active in the region at some block, so a track against silence has no ratio. The window includes its edge (|Δ| ≤ 6 dB). Prominence uses whole-file region energies and ignores `gain_db`; the floor applies after it. The rule fires above the 0.4 target with threshold 0 and span 0.6, so a ratio of 0.55 reaches severity 0.25.
   - *Phase 5 finding, for Phase 7:* on the clean mix, Keys+Pad (500) overlap at 0.74 and Bass+Pad (250) at 0.59, while the bass-boost fault gives Kick+Bass (63) only 0.19, because the denominator counts every block where the sustained bass plays. Phase 7 likely changes the denominator (for example, blocks where the less active track plays), not only the values. Until then the clean control without a reference is a strict xfail.
   - *Phase 7 (developer-approved, 2026-12-15):* masking is deferred, not tuned. No denominator, window or activity floor passes the suite at the 6 dB bass boost. Tried: blocks where the less active track plays (clean Snare+Keys 1000 rises to 1.0), a ±4 dB window (Kick+Bass 63 doesn't fire), and an activity floor 12 or 20 dB under each track's loudest block (no change that matters). The cause is in the signals, not the constants: the boosted bass sits about 8 dB under the kick's peaks in 63, the same relation the clean mix's Pad has to the Keys' onsets in 500, so any level-proximity measure scores clean Keys+Pad 500 (0.55 to 0.75) like the fault. Bass+Pad 250 sits on the ±6 dB window edge, and the boost lifts it from 0.59 to 0.90. Kick+Bass 63 only ranks top at a 9 to 12 dB boost. The Decision 6 starting values stay. The suite's masking expectations (`bass_boost_kick_region`, and "no masking finding" on the three controls) and the masking key-stability case are strict xfails. Every other rule is checked for real on the controls. See Open Questions.
   - *Phase 9 (developer-approved, 2026-12-16):* masking is off in reports. The placeholder fires on the clean mix (Keys+Pad 500, Bass+Pad 250), so leaving it on puts findings the LLM would cite into every report. `masking_rule` moves out of the default rule set; `build_report(masking=True)` and `run_rules(masking=True)` still run it, and the suite's masking xfails use that path. `meta.measure_versions` lists `masking` only when it ran. The follow-up is owned by a new feature, F5b (Masking model), in `docs/IMPLEMENTATION.md` §3, due before F10.
7. **Pairs:** masking runs on every unordered pair of non-master tracks (120 pairs for 16 tracks). Group and return tracks are included like audio tracks, since offline mode can't tell which tracks feed which group. *(agent's judgement, developer-approved 2026-12-16)*
8. **Gain per track (§6 Q3, Appendix B):** relations and the summed mix take an optional `gain_db` per track (default 0), added to that track's energies before comparing. Offline, nothing sets it. F8 sets it from the snapshot's fader. Pan isn't modeled, since the masking placeholder pools channels. F8 decides whether pan becomes a per-channel gain. *(agent's judgement, developer-approved 2026-12-16)*
9. **Reference input (§6 Q9):** a file path only, as `set_reference` already specifies. A probed reference track in Live waits for F8. The reference is measured with the F4 measurements at its own sample rate, so it doesn't need resampling, and a region above either file's Nyquist is skipped. *(agent's judgement, developer-approved 2026-12-16)*
10. **Loudness matching:** `loudness_match_gain_db` = mix integrated loudness − reference integrated loudness. The tonal delta per region is the mix's region energy minus the reference's region energy plus that gain. Level-type comparisons (loudness, crest, width, correlation) against the reference don't use the gain, since they compare the raw values. If either loudness is `null`, there's no reference delta and no reference comparison. *(agent's judgement, pending developer review)*
    - *Phase 6 (developer-approved, 2026-12-15):* the region delta is mix − (reference + gain), so a reference that differs only in level has every delta 0. A region that's silent on either side, or above either file's Nyquist, has no delta. A region only partly below the reference's Nyquist is still compared. `meta.reference` is left out, with a warning on stderr, when either loudness is `null`. `set_reference_output` takes the gain as an argument, since it depends on the mix. F6 decides what `set_reference` returns when the gain is undefined.
11. **Finding rules and severity:** each rule fires when its delta passes a threshold. Severity is `min(1, (|delta| − threshold) / span)`, so it's 0 at the threshold and 1 at threshold plus span. Candidates with severity 0 are dropped. The suite's **severity threshold** is 0.25. Starting rules, all tuned in the rules phase and then fixed in `docs/findings.md`:
    - `masking` (`band_overlap`, target 0.4): per pair and region.
    - `reference_delta` (`energy_db`, vs reference): per mix region, threshold 3 dB.
    - `loudness` (`integrated_lufs`, vs reference): the mix only, threshold 2 LU.
    - `crest` (`crest_db`): the mix vs the reference (threshold 2 dB), and vs a target of 8 dB below which a mix reads as over-compressed when no reference is set.
    - `transient` (`strength_db`, target 6 dB): tracks with at least 1 onset per second.
    - `stereo` (`correlation`, target 0): any stereo track or the mix below −0.2. Also (`width`) the mix vs the reference (threshold 0.1).
    - `spectral_balance` isn't produced in F5, since without a reference there's no target curve to compare against before listening. The reference delta covers tonal balance. *(agent's judgement, pending developer review)*
    - *Phase 4 (developer-approved, 2026-12-14):* a rule raises a candidate only when the value is on the bad side of its target. Starting spans: transient 4 dB (threshold 0), correlation 0.5 (threshold 0.2), crest vs target 4 dB (threshold 0). The transient rule skips the master. On the clean mix, with either seed, none of them fires.
    - *Phase 6 (developer-approved, 2026-12-15):* the reference comparisons fire in either direction, since too much and too little are both a mismatch. Spans: reference delta 6 dB, loudness 4 LU, crest 2 dB threshold and 4 dB span, width 0.2. With a reference, the crest target rule is off, so the crest key stays unique. Loudness, crest and width findings carry their measurement's version; reference-delta findings carry the reference relation's version. At these values, `squash_kick`, `compress_master`, `flip_keys_polarity`, `keys_high_mid_hump` and `hot_mix` already pass the suite. `narrow_master` gives width severity 0.226, just under the 0.25 threshold, so it stays a strict xfail for Phase 7 along with `bass_boost_kick_region` and the controls.
    - *Phase 7 (developer-approved, 2026-12-15):* the width-vs-reference threshold drops from 0.1 to 0.05, span 0.2 unchanged. The reference's width is 0.156, so a threshold of 0.1 let about two thirds of the image go before firing. The clean mixes differ from the reference by ±0.011, the master narrowed by 6 dB by −0.115 (severity 0.33) and by 12 dB by −0.145 (severity 0.48). Every other rule keeps its Phase 4 and 6 values. Within this branch `findings` stays 0.1.0, since no committed report recorded the old value. The key-stability tests use the 4 kHz Keys boost (6, 9 and 12 dB) and the narrowed master (−6, −9 and −12 dB), since the bass boost raises no Kick+Bass finding at 3 or 6 dB. The 16-track default report is 10,151 bytes compact with 12 findings.
12. **Ranking, cap and budget:** findings are sorted by severity descending, ties by key. Ids are `f1…fn` in that order. The default report keeps the top 12. `detail=full` keeps all of them, up to the schema's 50, so ids match between the two views. The budget is 12 KB of compact JSON for 16 tracks plus master with 12 findings and a reference, since each track summary alone is about 300 bytes. *(agent's judgement, developer-approved 2026-12-16)*
13. **Rounding:** values written to the report are rounded: dB and LU values to 0.01, ratios (`width`, `correlation`, `band_overlap`, `severity`) to 0.001, Hz edges to 0.1 as in F4. Measurements and rules work on full precision. Rounding happens only at the report boundary, so goldens are unaffected and the report stays small. *(agent's judgement, pending developer review)*
    - *Phase 4 (developer-approved, 2026-12-14):* the rounding covers the whole report, track summaries and detail included, not only findings. Onset rate rounds to 0.01.
14. **Fault suite design:**
    - The clean mix has six tracks (Kick, Snare, Hats, Bass, Keys, Pad), eight seconds at 48 kHz, with the master as their sum. Kick, Snare and Bass are mono and Keys and Pad are stereo, so stereo faults have something to act on.
    - The reference is the same arrangement rendered from a different seed, so it's close to the clean mix but not identical.
    - Cases (one fault each, the master re-summed after the fault): bass boost in the kick's region (masking: Kick+Bass, 63), squashed kick transient (transient: Kick), over-compressed master (crest: mix vs reference), narrowed master (stereo width vs reference), polarity-flipped Keys (stereo correlation: Keys), high-mid hump on Keys (reference delta: mix, 4000), whole mix 6 dB hot (loudness: mix vs reference).
    - Controls: the clean mix with and without the reference, and a second clean mix from another seed.
    - Audio is generated in memory in the tests, not committed: the golden folder is already 8.7 of its 10 MB, and F6 and F10 can call the generator. The generator is a plain-numpy module in `tests/faults/` with no analyzer imports (Appendix B). *(agent's judgement, developer-approved 2026-12-16)*
15. **Fixture snapshot:** `tests/faults/snapshot.json` has the six tracks plus master with positive LOM ids, realistic mixers, and devices with real Live class names and parameter ranges: EQ Eight on Bass and Keys, Compressor on Kick, Drum Buss on Snare, Utility on Pad, Glue Compressor and Utility on the master. F6's validator tests (device on track, out-of-range values) and F10's eval use it. *(agent's judgement, developer-approved 2026-12-16)*
16. **Rule-set version:** `meta.measure_versions` gets `masking`, `reference_delta` and `findings` (the rule set and its thresholds), each 0.1.0 and `placeholder`. Changing a threshold bumps `findings`, so F9 can tell when two reports' findings aren't comparable. *(agent's judgement, developer-approved 2026-12-16)*

## Open Questions

None block F5. Dependencies:

- **F6 (in progress, parallel):** reuses `build_report` and the offline convention. If F6 also bumps the mix report (§6 Q8 `goal_targets`), whichever branch merges second takes the next minor version and reruns codegen.
- **F8:** wires fader gains into Decision 8 and may add pan. Until then, offline relations treat every track at unity.
- **F9:** matches on the Decision 4 key. The LOM-id-across-reload gap is F9's.
- **§6 Q10:** the masking model stays a placeholder until listening. *Phase 7:* it can't pass the fault suite (Decision 6 Phase 7 note), so the masking parts of Success Criteria 1 and 2 are deferred, and the suite carries them as strict xfails. Open: whether the fix is a masking model that tells a sparse track under a sustained one from two sustained parts at similar levels, a cleaner generated mix (with its own reasons, not "so the rule fires"), or both. *Phase 9:* F5b (Masking model) in `docs/IMPLEMENTATION.md` §3 picks it up, before F10. Until then, reports carry no masking findings.

## Constraints

- Hard rules in `CLAUDE.md`: every measurement, relation and rule carries `status: placeholder`, no third-party audio is committed and the fault audio is generated from fixed seeds, the Python version is the spec (ADR-005), and generated code isn't hand-edited.
- `analyzer/` stays on Python 3.12+ with uv, pyright strict and ruff.
- `leap/` is a submodule and isn't edited.
- No developer time in Live is needed for any phase.

## Assumptions

- The fault classes of §5 can be made unambiguous in generated audio with placeholder rules. If one can't be made to rank top without breaking a control, that's recorded as a Decision change, not hidden by tuning the generator to the rule.
- F4's filter bank output can be split into blocks without changing its whole-file values.
- A report of about 10 KB is close enough to "a few KB" for v1. If not, the next step is dropping per-track fields the findings already carry.

## Out of Scope

- `spectral_balance` findings without a reference (Decision 11).
- Goal-driven targets and `goal_targets` (§6 Q8, F6).
- The report store, MCP and `analyze_files` (F6).
- Deltas and re-measure (F9). F5 only fixes the key they match on.
- Applying fader and pan from a live snapshot, and a probed reference track (F8).
- Partial-loudness masking, per-band width and short-time correlation (after listening).
- The advice eval (F10), apart from the fixture snapshot and fault suite it reuses.
- Any change to the probe, the companion device or the Live set.
