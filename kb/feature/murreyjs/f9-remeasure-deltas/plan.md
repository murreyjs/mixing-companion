# F9 Re-measure and Deltas Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-17

---

## Overview

Phase 1 lands the mix report 0.5.0 bump and its fixtures, since F7 regenerates code in parallel. Phase 2 builds the delta core as a pure function: track matching, outcomes, ordering, notes and the summary view. Phase 3 adds goal-target scoring to it. Phase 4 runs the synthetic-fault suite through it and adds `analyze --previous`. Phase 5 adds `remeasure` to the service and the MCP server. Phase 6 writes the docs and runs the full offline check, which is where the offline half can open a PR (goals.md Decision 11). Phase 7 is the in-Live half and waits for F8. The spec is F9 in `docs/IMPLEMENTATION.md` §3. The choices are the Decisions in [goals.md](goals.md).

**Development Approach:** TDD. Fixtures, the table of delta cases and `expected_deltas.json` come before code. The delta core and goal scoring are pure functions, tested directly on hand-built reports. The service and MCP layers are thin and tested end to end, as in F6.

**Time in Live:** Phase 7 only, about an hour of the developer's time, after F8 merges. Phases 1–6 run without the developer and without Live.

### Overall Assessment

- **Complexity:** MEDIUM. The outcome rules, track matching and goal scoring carry the detail. The service and MCP parts follow F6's pattern.
- **Risk:** MEDIUM. F8's API and Live's capture-to-capture noise are unknown until Phase 7 (see Risk Mitigation).

## Phase 1: Schema bump and fixtures

### Goals

- The mix report is at 0.5.0 with fixtures, and the generated code is regenerated (goals.md REQ-10, Decision 6).

### Approach

- **Fixtures first**, under `schemas/fixtures/{valid,invalid}/mix-report/v0/mix-report/`:
  - Valid: a re-measure report whose items carry `before_id`, `after_id`, `before_severity` and `after_severity`, with one `resolved`, one `new` and one `improved` item, a `notes[]` entry of each code, and a `goals[]` entry of each outcome. Update `schemas/mix-report/v0/examples/remeasure.json` to the same shape, so the documentation example shows 0.5.0.
  - Invalid, one rule each, with `cases.json` pointers: an unknown note code, a goal outcome outside the enum, `before_severity` above 1, a `before_id` that doesn't match the finding id pattern, and a goal entry without `outcome`.
- **Then the schema** (`mix-report.schema.json`), every new field optional and described with "Added in 0.5.0":
  - `DeltaItem`: `before_id` and `after_id` (the `Finding.id` pattern), `before_severity` and `after_severity` (0 to 1).
  - `Deltas.notes[]`: `DeltaNote` `{code, message}`, `code` in `versions_differ`, `tracks_differ`, `tracks_remapped`, `inputs_unchanged`.
  - `Deltas.goals[]`: `GoalDelta` `{target_index, before, after, change, unit?, outcome, message?}`, `before`, `after` and `change` nullable numbers, `outcome` in `toward`, `away`, `unchanged`, `unscored`.
- Then `tools/codegen.sh`. `tools/codegen.sh --check` and `tests/contracts/run.sh` pass in Python, TS and C++.
- `report/build.py`'s `SCHEMA_VERSION` stays 0.4.0 until Phase 2 writes deltas, so Phase 1 is schema-only.

### Testing

- The new fixtures pass, and the invalid ones fail at their pointers, in Python and TS through `tests/contracts/run.sh`.
- The existing analyzer tests, and the companion's build and tests with the regenerated TS types, still pass.

### Success Criteria

- [x] Mix report 0.5.0 is in place with fixtures, and the codegen drift check and `tests/contracts/run.sh` pass.

### Explicitly Deferred

- Writing 0.5.0 reports (Phase 2).
- The `docs/contracts/README.md` row (Phase 6).

### Rationale

F7 is changing the snapshot and device-protocol schemas on another branch, and both branches regenerate `generated/`. Landing F9's bump first keeps the conflict window short.

### Risk

LOW: a `generated/` conflict with F7, resolved by rerunning `tools/codegen.sh` (see Risk Mitigation).

---

## Phase 2: Delta core

### Goals

- A pure `compute_deltas(previous, current)` gives the `deltas` block by goals.md REQ-1 to REQ-4 and REQ-6, Decisions 3 to 8, at 100% branch coverage.

### Approach

- **`mixcompanion/report/deltas.py`**, its docstring the spec for any native port (ADR-005), as in `report/findings.py`:
  - `match_tracks(previous, current) -> TrackMatch`: by `lom_id`, then a unique name (case-sensitive, then case-insensitive) among unmatched tracks, then name plus `index`. It returns the id map, the remaps and the tracks left unmatched on each side (Decision 5).
  - `rekey(finding, id_map) -> str`: the previous finding's key with its track ids replaced. It parses the key by the frozen format, so it needs no rule knowledge.
  - `outcome(before, after, unit) -> Outcome` on `|delta|` with `TOLERANCE = {"dB": 0.5, "LU": 0.5, "LUFS": 0.5, "ratio": 0.02}` (Decisions 3 and 4). A unit not in the table raises, so a new unit can't slip through untested.
  - `compute_deltas(previous: MixReport, current: MixReport, *, inputs_unchanged: bool = False) -> Deltas`: matches tracks, rekeys, pairs findings by key, fills ids and severities, orders the items (Decision 3), and adds the notes (Decision 7). Whether the inputs changed is the caller's to know, so it's a flag.
  - `DELTAS_VERSION = "0.1.0"`. A report with deltas lists `deltas` in `meta.measure_versions` with `status: placeholder`. One without doesn't, as with `masking`.
  - `summary_deltas(deltas, previous, current) -> Deltas`: only the items whose key is in either report's top 12 (Decision 8). `report/build.py`'s `summary_report` calls it when the report has deltas.
- **`report/build.py`:** `build_report` gains an optional `previous: MixReport` and `inputs_unchanged: bool`, and sets `deltas` from `compute_deltas` on the full findings. `SCHEMA_VERSION` becomes 0.5.0.

### Testing

- One table in `analyzer/tests/unit/report/test_deltas.py`, each row a pair of small hand-built reports (a helper builds a report from a list of `(key, value, compare_value, unit, severity)` and tracks), with the expected items and notes:
  - each outcome: `resolved`, `new`, `improved`, `worse`, `unchanged`
  - the tolerance edge for dB and for ratio: exactly at it is `unchanged`, just past it isn't
  - a finding that crosses its target (delta changes sign) but gets closer: `improved`
  - a reference finding whose comparison value moved because the loudness-match gain moved: judged on `|delta|`, not `value`
  - a key outside the default top 12 but inside 50 is matched
  - ordering by the larger severity, ties by key
  - track matching: renamed track (same id), reloaded set (new ids, same names), reordered tracks, two tracks with the same name told apart by index, an unmatched track (`tracks_differ`), band and pair keys rekeyed
  - notes: each code, `versions_differ` naming the measurements, and none on an identical pair
  - `summary_deltas` keeps exactly the union of both top-12 key sets
- `build_report(previous=…)` writes a 0.5.0 report that validates against the schema, with `deltas` in `meta.measure_versions`. Without `previous`, there's no `deltas` and no version entry.
- Branch coverage of `report/deltas.py` is 100%.

### Success Criteria

- [ ] The table-driven tests pass, including track remapping and every note code, at 100% branch coverage of `report/deltas.py`.
- [ ] `build_report` writes valid 0.5.0 reports with and without `previous`.

### Explicitly Deferred

- Goal scoring (Phase 3).
- `inputs_unchanged` detection, which needs file hashes in the store (Phase 5). The core only takes the flag.

### Rationale

A pure function on two reports is all the offline and the in-Live paths share. Testing it on hand-built reports covers cases the fault suite never produces, such as a reloaded set.

### Risk

LOW.

### Complexity

MEDIUM: the matching fallbacks and the ordering rules.

---

## Phase 3: Goal-target scoring

### Goals

- `deltas.goals[]` scores each `meta.goal_targets` item before and after (REQ-8, Decision 10).

### Approach

- **`mixcompanion/report/goals.py`:** `score_goals(previous, current, items) -> list[GoalDelta]`, called by `compute_deltas` when the current report has `meta.goal_targets`. Targets are read from the current report, since `remeasure` carries them over.
- **Reading a value:** a table from `measure` to a reader on a track summary (`integrated_lufs`, `crest_db`, `width`, `correlation`, `strength_db`), and `energy_db` with `band_hz` read from `detail.region_energies`, at the region containing the band's center. The track is found by name (case-sensitive, then case-insensitive), or is the master when no track is named.
- **Outcome:** `increase` and `decrease` compare `change` with the unit's tolerance from Phase 2. `target` compares the distance to `target_value` before and after. `match_reference` takes the matching reference finding's delta item (`reference_delta` for `energy_db` with a band, otherwise `loudness`, `crest` or `width` on the mix) and maps `resolved` and `improved` to `toward`, `worse` and `new` to `away`, and `unchanged` to `unchanged`. No reference finding on either side means the mix is already within its threshold, which is `unchanged`.
- **Unscored,** with a message: an unknown measure, an unknown track, no master when none is named, a missing value on either side, a `target` without `target_value`, and `match_reference` without a reference in either report.

### Testing

- `analyzer/tests/unit/report/test_goals.py`, table-driven on hand-built reports: each direction toward, away and within tolerance; `energy_db` with a band; each unscored reason; a target on a named track and on the master.
- A report with goal targets and `previous` validates against the schema.

### Success Criteria

- [ ] Each direction and each unscored reason is covered by a passing test, and `report/goals.py` has full branch coverage.

### Explicitly Deferred

- Measures other than the six above. A target on any other measure is unscored until a later feature adds its reader.

### Rationale

F6 stored goal targets and handed scoring to F9 and F10. Scoring them on the same before and after reports costs one small module, and gives the user a direct "did my goal move" answer that F10's finding-based eval doesn't.

### Risk

LOW. If the developer overrules Decision 10, this phase is dropped and `goals[]` stays unused in the schema.

---

## Phase 4: Fault-suite re-measure and the CLI

### Goals

- The F9 "Done when" holds offline: removing each non-masking fault resolves its finding and leaves unrelated ones unchanged, matched by key (REQ-1, REQ-2, Decision 2).
- `mixcompanion analyze --previous` works (REQ-9, Decision 12).
- The re-measured budget set stays at or under 16 KB (Decision 8).

### Approach

- **`tests/faults/expected_deltas.json`, written first:** per non-masking case (`squash_kick`, `compress_master`, `narrow_master`, `flip_keys_polarity`, `keys_high_mid_hump`, `hot_mix`), the target key, its outcome after the fix (`resolved`), and the `related` keys allowed to move. A second block lists the half fixes (`keys_high_mid_hump` 12 → 6 dB and `narrow_master` −12 → −6 dB) with outcome `improved`. `bass_boost_kick_region` is listed as deferred to F5b. A test in `test_fixtures.py` checks the file's shape and that every key follows the key format.
- **`analyzer/tests/faults/test_remeasure.py`:** for each case, build the faulty report and the fixed one in process (through `run.py`'s helper and the generator's size-0 faults or the clean mix), with `previous` set, and check:
  - the target key has the expected outcome
  - every other key is `unchanged`, except the `related` ones
  - the reverse direction (clean → faulty) gives `new` or `worse` for the target
  - a clean mix re-measured against itself has only `unchanged` items and no notes
- The faulty reports are built once per case and shared across the checks with a module-scoped fixture, since the suite is slow (about 110 s in F5).
- **CLI:** `analyze --previous PATH` reads the report, validates it, and passes it to `build_report`. A summary report as `--previous` prints a warning on stderr. One CLI test on golden audio: a full report written with `--detail full --out`, a file changed, then `--previous` gives a deltas block that validates.
- **Budget:** `test_budget.py` gains a case: the 16-track set at its gains, then again with three tracks' gains changed, re-measured with `previous`. The default report is at most 16 KB compact, with at most 24 items.

### Testing

- As above. `uv run pytest tests/faults` time is recorded against F5's 110 s, not gated.

### Success Criteria

- [ ] Every non-masking fault case gives `resolved` for its target and `unchanged` for every unrelated key, and both half fixes give `improved`.
- [ ] `analyze --previous` writes a valid report with deltas.
- [ ] The re-measured budget report is at most 16 KB.

### Explicitly Deferred

- The masking case (F5b, which adds it to `expected_deltas.json`).
- Noise in Live (Phase 7).

### Rationale

This is the offline half of "Done when" and the §5 "Re-measure" row. Running it in process keeps the slow suite from doubling, and the CLI test covers the file path separately.

### Risk

MEDIUM: a fix may move findings that aren't obviously related (for example, removing the hot mix changes the loudness-match gain). The `related` list records each one with a reason. An unexplained move is a finding about the rules, not a reason to widen the tolerance.

---

## Phase 5: `remeasure` in the service and the MCP server

### Goals

- `remeasure` works as a plain function and as an MCP tool over HTTP and through the shim (REQ-5, REQ-6, REQ-7, Decisions 1, 7 and 9).

### Approach

- **Store:** `Inputs` gains `file_hashes`, the SHA-256 of each path, the master and the snapshot file, taken when the files are read. `Inputs.from_json` accepts inputs without it (stores from F6), and those get no `inputs_unchanged` note.
- **`service/core.py`:** `Service.remeasure(request: RemeasureInput) -> MixReport`:
  - Loads the stored report and inputs. Inputs that aren't offline (F8's, later) raise a `ServiceError` saying re-measure from Live needs F8, until Phase 7.
  - Measures the reference again from the stored path and section, then calls `run_analysis` with the stored paths, master, snapshot path, tempo, goal, goal targets and that reference, with `previous` set to the stored report and `inputs_unchanged` from the hashes.
  - Stores the new report with the same inputs (new hashes) and returns `summary_report`, which keeps the summary deltas.
  - A missing file, a changed sample rate or an unknown id is a `ServiceError`, as in `analyze_files`.
- **`run_analysis`** gains `previous` and `inputs_unchanged` and passes them to `build_report`. `analyze_files` is unchanged.
- **MCP:** add `remeasure` to `mcp_server/schemas.py`'s `TOOLS` and a handler in `server.py`, with a text summary of the top delta items (outcome, key, ids). Its description says offline it re-reads the same files. `advice_rules.md` gains the re-measure rule (Decision 9). The bundled schemas already include `remeasure`.

### Testing

- Service, on golden audio in a temp home: analyze, overwrite one file with a gain change, remeasure, and check the deltas move and the report validates against `remeasure-output`. Also a remeasure of a remeasure (compares to the immediate previous), an unchanged file (`inputs_unchanged` note), a deleted file (error), an unknown id (error), the stored reference used after `set_reference` changes the session's, and inputs from an F6-era `inputs.json` without hashes.
- MCP: `remeasure` is listed with its schemas, and the scripted client test calls it over HTTP and through the shim. A bad id is a tool error, not a crash. `tools/inspect_mcp.sh` calls it.
- The prompt test checks `advice_rules` mentions `remeasure`.

### Success Criteria

- [ ] `Service.remeasure` passes its tests, and its output validates against `remeasure-output`.
- [ ] The scripted MCP client test calls `remeasure` over HTTP and through the shim, and `tools/inspect_mcp.sh` calls it.
- [ ] `advice_rules` and the tool description tell the model when to call `remeasure` and how to report deltas.

### Explicitly Deferred

- Re-measure of a report from Live (Phase 7).
- Windows: the daemon and shim tests skip there, as in F6.

### Rationale

Everything below the MCP layer already exists. `remeasure` is `run_analysis` on stored inputs plus `previous`, so the offline and CLI paths share one code path.

### Risk

LOW to MEDIUM: a merge conflict with F7 in `TOOLS` and `server.py`, where F7 registers `snapshot`. It's resolved by keeping both.

---

## Phase 6: Docs and offline final check

### Goals

- The offline half is documented and every offline success criterion passes (Decision 11).

### Approach

- `docs/findings.md`: a Deltas section with the track matching, outcomes, tolerances, ordering, notes, the summary view and goal scoring, pointing at the module docstrings.
- `docs/mcp.md`: `remeasure` in the tools table, the offline flow (re-export over the same files, then re-measure), and the prompt rule.
- `docs/contracts/README.md`: the mix report 0.5.0 row.
- `docs/IMPLEMENTATION.md`: a dated F9 note in §3 (offline half done, in-Live half waiting for F8 if it hasn't merged) and in §4.1 (the 0.5.0 delta fields).
- `tests/faults/README.md`: `expected_deltas.json` and `test_remeasure.py`.
- Full check: analyzer pytest with coverage, ruff, pyright, `tools/check_third_party.py`, `tests/contracts/run.sh`, `tools/codegen.sh --check`, the companion build and tests.

### Testing

- The full check above.

### Success Criteria

- [ ] The docs above are updated and pass `check-md` where it applies.
- [ ] The full check passes.

### Explicitly Deferred

- The in-Live criterion (Phase 7), recorded in IMPLEMENTATION.md §3 if F8 hasn't merged.

### Rationale

This is the PR boundary for the offline half if F8 isn't ready. Recording the split in IMPLEMENTATION.md keeps it visible, as F3 and F6 did with their deferrals.

### Risk

LOW.

---

## Phase 7: Re-measure in Live (needs F8 and the developer in Live)

### Goals

- `remeasure` works on a report from `listen`, the noise tolerance is set from Live, and a known EQ cut passes the in-Live "Done when" (REQ-11, Decision 4).

### Approach

- **Re-measure from Live:** in `Service.remeasure`, inputs from `listen` call F8's capture path with the stored section and tracks, then build the report with `previous`, as offline. The exact call follows F8's API (see Assumptions in goals.md). The snapshot is the device's current one, so LOM ids match unless the set was reloaded, which Decision 5 covers.
- **Test set:** `tests/live/f9-remeasure.als` (or F8's test set, if it fits) with a few tracks, probes on each, and an EQ Eight on one track with a known band. The steps are written in `tests/live/` as a checklist. **Mute the master or monitors**: nothing here needs sound.
- **Repeatability:** `listen` once, then `remeasure` five times with no change. A small script reads the stored reports and records, per unit, the largest spread of each finding's `|delta|`. The tolerances become the larger of the placeholder and twice that spread, and `deltas` is bumped if they change.
- **EQ cut:** `listen`, cut the known band by a fixed amount by hand, `remeasure`. The target finding is `improved` or `resolved`, and unrelated findings are `unchanged`.
- Results go in `kb/feature/murreyjs/f9-remeasure-deltas/phase-7-results.md` and a dated note in IMPLEMENTATION.md §3.

### Dependencies

- F8 merged: `listen`, the capture path in the daemon, and the device's transport.
- About an hour of the developer's time in Live on macOS. Windows in Live stays deferred with F3's checks.

### Testing

- An automated test with a fake capture (recorded WAVs played through F8's capture test double) covers the Live branch of `Service.remeasure`. The in-Live steps are manual.

### Success Criteria

- [ ] The noise tolerance per unit is measured in Live and recorded, and the constants are updated if needed.
- [ ] On the test set, a known EQ cut shows the target finding `improved` or `resolved` and unrelated findings `unchanged`, matched by key.
- [ ] Re-measure of a `listen` report is covered by an automated test with a fake capture.

### Explicitly Deferred

- Automated parameters in the section (F8 decides how automation is handled, §6 Q3).
- Windows in Live (F12 at the latest).

### Rationale

Only Live can say how much measurements move between two passes of the same audio. Setting the tolerance before the EQ test keeps "within noise" from being tuned to pass it.

### Risk

MEDIUM: F8's API isn't known yet, and a large spread between passes would point at capture, not at F9 (goals.md Open Questions).

---

## Risk Mitigation

### Parallel schema work in F7

F7 bumps the snapshot to 0.2.0 and device-protocol to 0.2.0 and registers the `snapshot` tool. F9 bumps only the mix report.

#### Mitigation

Land Phase 1 first. Whichever branch merges second rebases and reruns `tools/codegen.sh`. `generated/` is never merged by hand. The `TOOLS` tuple and `server.py` keep both tools.

### F8 not ready

Phase 7 can't start until F8 merges.

#### Mitigation

Phases 1–6 don't depend on F8. The offline half can merge on its own, with the in-Live criterion open and recorded (goals.md Decision 11).

### A fix moves unrelated findings

Removing a fault can move findings that aren't the target, through the mix loudness or the loudness-match gain.

#### Mitigation

`expected_deltas.json` lists each allowed `related` key with a reason. An unexplained move is investigated as a rule issue and recorded, not hidden by a wider tolerance.

### Slow fault suite

F5's suite already takes about 110 s.

#### Mitigation

Faulty reports are built once per case in a module-scoped fixture, and the re-measure tests run in process, not through the CLI.

## Decision Points

### After Phase 1

The developer reviews the 0.5.0 fields before code writes them.

### After Phase 4

If any unrelated key moves for a reason that isn't in `related`, the developer decides between a rule fix (bumping `findings`) and a recorded exception.

### After Phase 6

Open the offline PR, or wait for F8 and run Phase 7 on this branch (goals.md Decision 11).

## Notes

- Masking stays off in reports, so no masking keys appear in the suite's deltas until F5b.
- The delta core takes reports, not audio, so F11's feature mode needs no change to it.
