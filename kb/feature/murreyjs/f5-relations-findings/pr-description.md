# F5 Relations, Findings and the Fault Suite

**Branch:** `murreyjs/f5-relations-findings`<br>
**Base Branch:** `main`<br>
**Completion Summary:** [`kb/feature/murreyjs/f5-relations-findings/completion-summary.md`](completion-summary.md)

---

## Summary

F5 turns F4's per-track measurements into findings, so the report's `findings` list is no longer empty and the LLM has something to cite (ADR-002). It adds a loudness-matched reference comparison, a pairwise masking relation, a rule set with severity, ranking and stable finding keys, and a size budget for the default report. A seeded synthetic-fault suite is the quality gate until listening (IMPLEMENTATION.md §5). **Masking ships but is off in reports:** no placeholder setting passes the suite, and it fires on the clean mix. The new **F5b. Masking model** in IMPLEMENTATION.md §3 owns the fix, due before F10. Every relation and rule carries `status: placeholder`.

## Key Changes

- **Contract:** the mix report goes to 0.3.0, additive only. Track detail gains optional `band_energies` and `region_energies`, and the default summary leaves `band_energies` empty. The fixtures came first, then the regenerated pydantic and TypeScript types.
- **Measurements:**
  - `measures/bands.py` gives mean squares per 100 ms block from the same filtering pass. F4's goldens and the `bands` version are unchanged.
  - `measures/regions.py` adds the ten octave regions that findings are keyed on.
- **Relations (`analyzer/src/mixcompanion/relations/`):**
  - `reference.py`: reference measures at the reference's own sample rate, the loudness-match gain and the per-region tonal delta.
  - `masking.py`: band overlap over time per pair and region. It runs only with `masking=True`.
- **Findings (`analyzer/src/mixcompanion/report/`):**
  - `rules.py`: reference delta, loudness, crest, transient strength, stereo correlation and width. Severity is a linear ramp past each rule's threshold. Masking is in `DEFERRED_RULES`.
  - `findings.py`: ranking by severity, keys `<type>:<measure>:<tracks>[:<region>]`, ids `f1…fn`, top 12 in the default report and up to 50 with `detail=full`.
  - `mix.py`: master-level rules use the `master` track, or the gain-adjusted sum of the tracks when there isn't one.
  - `build.py` fills `findings` and `meta.reference`, and rounds every value at the report boundary.
- **CLI:** `mixcompanion analyze --reference FILE`. `--detail full` adds band and region energies and the uncapped finding list.
- **Fault suite (`tests/faults/`):** a plain-numpy six-track generator with seven fault cases and three clean controls, `expected.json` written before the rules, and a fixture snapshot with real Live device classes for F6 and F10. The tests are in `analyzer/tests/faults/` and run each case through the CLI.
- **Docs:**
  - New: `docs/findings.md`, with every region, relation, rule and constant.
  - Updated: the contracts, measurements, docs and analyzer READMEs, and `tests/faults/README.md`.
  - `docs/IMPLEMENTATION.md`: dated F5 notes, the new F5b entry, §4.1, and §6 Q3, Q9 and Q10.

## Testing

- **Coverage:** 99.12% of lines and 96.7% of branches, 98.70% combined (floor 50%). Every F5 module is at 100%. The gaps are all in F3's `capture/` and F2's `probe_frame.py`.
- **Test count:** 1,099 analyzer tests, 249 of them new. 1,093 pass, 1 is skipped (the opt-in timing check) and 5 are strict xfails, all masking. The companion passes 226 of 226.
  - fault suite: each fault is the top finding of its type on the right tracks and region at severity 0.25 or above, and each clean control has none, with and without a reference
  - keys: format, uniqueness, and the same key across runs and three fault sizes
  - size budget: 16 tracks plus master with a reference and 12 findings is 10,215 bytes, against 12 KB
  - analytic and property tests for regions, per-block bands, masking and the reference
- **Other checks that pass:**
  - ruff, ruff format and pyright (strict)
  - `tests/contracts/run.sh` (Python, TypeScript and C++) and `tools/codegen.sh --check`
  - `tools/gen_golden.py --check` and `tools/check_third_party.py`
  - `check-md` on all tracked Markdown files

## Breaking Changes

None in the contract: 0.3.0 is additive. Two changes in behavior:

- The default report's `TrackSummary.band_energies` is now empty. The band data is in `detail` with `--detail full`.
- Default reports never contain masking findings, though the schema and fixtures allow them.

No consumer on `main` depends on either.

## Review Focus

- **Rules and constants:** `docs/findings.md` and the `rules.py` docstring. Phase 7 tuned the thresholds and spans against the fault suite ([goals.md](goals.md) Decision 11).
- **Finding key and regions:** F9's deltas and F10's eval match on the key, so its format is frozen ([goals.md](goals.md) Decisions 3 and 4).
- **Masking deferral:** [goals.md](goals.md) Decision 6 records what was tried in Phase 7 and why the suite's signals can't separate a fault from the clean mix. Check that the five xfails and the off-by-default path are the right holding pattern until F5b.
- **F6 merge order:** F6 (`murreyjs/f6-mcp-service`) also uses mix report 0.3.0, for `meta.goal_targets`. Whichever branch merges second:
  - moves its fields to 0.4.0 and reruns `tools/codegen.sh`
  - moves its goal and reference wiring onto the merged `build_report` signature
  - F6 should then call `set_reference_output(reference, loudness_match_gain_db)` and not build that output itself
- **Known limitations:**
  - `pytest tests/faults` takes about 108 s against a 60 s target.
  - The hand-written F2 fixtures use illustrative `band_hz` values. `docs/contracts/README.md` says so.
  - LOM ids change across a set reload, so keys won't match across one. F9 owns this.

## How to Verify

1. Check out the branch: `git checkout murreyjs/f5-relations-findings`
2. Install: `(cd analyzer && uv sync)`
3. Run the tests: `(cd analyzer && uv run pytest)`. Expect 1,093 passed, 1 skipped and 5 strict xfails, all masking.
4. Check contracts and golden audio: `tests/contracts/run.sh`, `tools/codegen.sh --check` and `(cd analyzer && uv run python ../tools/gen_golden.py --check)`
5. Try it: `uv run --project analyzer python tests/faults/generate.py --out /tmp/faults hot_mix`, then analyze the written tracks with `--master` and `--reference` as `tests/faults/README.md` shows.

---

**For full implementation details, test strategy and documentation:** see [`completion-summary.md`](completion-summary.md) in the feature directory.
