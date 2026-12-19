# F9 Re-measure and Deltas Goals

**Author:** Joseph Murrey<br>
**Date:** 2026-12-17

---

## Quick Summary

F9 adds the `remeasure` MCP tool. It measures a stored report's inputs again and returns a new report whose `deltas` say, finding by finding, what moved. Findings are matched by their stable key, not by the report-local id. The delta core and the offline path are built first, against the synthetic-fault suite. The in-Live check waits for F8's `listen`.

## Executive Summary

F9 closes the loop that ADR-001 relies on: the user turns a knob, asks to re-measure, and sees whether the target finding shrank. Without it, nothing checks a suggestion against the mix it was meant to fix. ADR-001 defers agent-applied changes until re-measure logs show suggestions move their findings, so F9 is also how that question gets answered later.

F9 builds on F5's frozen finding key (`<type>:<measure>:<tracks>[:<region>]`) and on F6's report store, which keeps each report's inputs so a report can be re-run. The delta core is a pure function from two reports to a `deltas` block. Offline, `remeasure` re-reads the same files, so the user re-exports stems over them before asking. In Live, `remeasure` captures the same section again through F8's capture path. That half, and the in-Live part of "Done when", waits for F8.

**Spec:** the goal, "Touches" and "Done when" of [F9 in `docs/IMPLEMENTATION.md` §3](../../../../docs/IMPLEMENTATION.md#f9-re-measure-and-deltas), the `deltas` bullet of §4.1, the `remeasure` row of §4.4, the "Re-measure" row of §5, and §6 Q8 (goal targets). Keys, ranking and regions are in [findings.md](../../../../docs/findings.md#keys-ranking-and-rounding). This file doesn't repeat those. On any conflict, `docs/IMPLEMENTATION.md` wins.

**Usable:** offline, "re-export the stems, then re-measure" in Claude Code or Claude Desktop. In Live, after F8, "turn the knob, then re-measure".

## Risk and Complexity Assessment

**Overall Risk:** MEDIUM

- **F8 isn't started.** The in-Live half of "Done when" (a known EQ cut on a test set) needs F8's `listen` and its capture path. The offline half doesn't. Decision 11 splits the feature so the offline half can merge on its own.
- **Noise in Live is unknown.** Offline runs are deterministic, so "unrelated findings stay within noise" can't be measured offline. The tolerance starts as a placeholder and is set from capture-to-capture repeatability in Live (Appendix B, Decision 4).
- **Masking is off in reports** until F5b. The masking fault case can't be re-measured in F9.

**Overall Complexity:** MEDIUM

- A pure delta core with track matching and outcome rules, one schema bump, a service method, one MCP tool, goal-target scoring, and fault-suite regression tests. Each part is small. The outcome rules carry most of the detail.

## Objectives

1. Meet the F9 "Done when" in §3: offline in this branch, and in Live once F8 merges.
2. Fix how findings are matched across re-measures, including when LOM ids change (the gap F5 handed to F9).
3. Score each report's `goal_targets` before and after, as F6 deferred to F9 (§6 Q8).

## Requirements

### Functional Requirements

- REQ-1: **Delta core.** A pure function takes the previous and the new report (full detail) and returns a `deltas` block: `previous_report_id` and one item per finding key in either report. Each item has `before`, `after`, `change` and an `outcome` (`resolved`, `improved`, `unchanged`, `worse` or `new`), by Decision 3. It does no I/O, and the same inputs always give the same output.
- REQ-2: **Matched by key.** Items are matched on the finding `key`, never on `id`. Before matching, the previous report's tracks are mapped to the new report's tracks (Decision 5), so a key survives a LOM id change when the track can be identified another way.
- REQ-3: **Ids and severities beside the key.** Each item also carries the finding's id and severity in each report where it appears (Decision 6), so the model can say "f3 shrank from 0.8 to 0.2" while the match stays on the key.
- REQ-4: **Notes on comparability.** The deltas carry a note when the two reports aren't fully comparable: measurement or rule versions differ, the tracks differ, tracks were remapped, or the input files haven't changed since the previous report (Decision 7).
- REQ-5: **`remeasure` (offline).** `remeasure(report_id)` loads the stored report and its inputs, measures the same files again (Decision 1), builds a new report with the same goal, goal targets and reference, computes its deltas against the previous report, stores it with the same inputs, and returns its summary with `deltas`. An unknown id, a missing file or a changed sample rate is a tool error with a message the model can show.
- REQ-6: **Summary size.** The default `remeasure` output keeps the deltas for keys in either report's default (top 12) findings. `get_report(detail=full)` on the new report has every item (Decision 8).
- REQ-7: **MCP tool.** `remeasure` is registered on F6's server with its `schemas/mcp/v0` input and output, and works over HTTP and through the shim. The `advice_rules` prompt tells the model when to call it and how to report deltas (Decision 9).
- REQ-8: **Goal-target scoring.** When the report has `meta.goal_targets`, the deltas also say, per target, the measured value before and after and whether it moved toward the target (Decision 10).
- REQ-9: **CLI.** `mixcompanion analyze … --previous REPORT.json` adds `deltas` against a report file, through the same core, so deltas can be scripted without the daemon (Decision 12).
- REQ-10: **Schema change**, as a minor bump with fixtures first and then `tools/codegen.sh`, landed in Phase 1: mix report 0.4.0 → 0.5.0 (Decision 6). The MCP tool schemas don't change.
- REQ-11: **In Live (after F8).** `remeasure` on a report from `listen` captures the same section again through F8's capture path and returns deltas the same way. The noise tolerance is set from repeated captures of an unchanged section (Decision 4).

### Non-Functional Requirements

- **Never writes to the Live set.** Offline `remeasure` has no device link. In Live it uses only F8's play, stop and set loop (ADR-001, ADR-004).
- **The LLM never sees audio.** `remeasure` returns a report, like `analyze_files` (ADR-002).
- **Every rule stays a placeholder.** The delta tolerances are versioned as `deltas` in `meta.measure_versions` with `status: placeholder`, like F5's `findings` entry.
- **Report size.** The default `remeasure` report for F5's 16-track budget set stays at or under 16 KB of compact JSON: F5's 12 KB plus at most 24 delta items (Decision 8).
- pyright strict and ruff pass on all new code. No new runtime dependency.

### Testing Requirements

- Level 1 coverage baseline from `kb/leap-settings.md`. The delta core has 100% branch coverage, like the validator, since it's a small pure function whose cases can all be listed.
- **Delta core, table-driven,** on hand-built report pairs: each outcome, the noise edge on each unit, a finding outside the default cap, ordering, LOM id remapping (renamed track, reordered tracks, ambiguous names), and each note code.
- **Fault suite** (§5 "Re-measure" row): for every non-masking fault, report on the faulty mix, apply the fix in code (the clean mix, or a fault of size 0), re-measure, and assert the target key is `resolved` and every unrelated key is `unchanged`. Also a half fix (`improved`) and the reverse (`new` or `worse`). Expectations are written to a file before the code (Decision 2).
- **Service:** `remeasure` on golden audio after overwriting a file, a remeasure of a remeasure, an unknown id, a deleted file, an unchanged file (the note), and the stored reference used rather than the session's current one.
- **MCP:** the scripted client test calls `remeasure` over HTTP and through the shim, and its output validates against `remeasure-output`. `tools/inspect_mcp.sh` calls it too.
- **Size:** the 16-track budget set re-measured stays at or under 16 KB.
- Contract tests (`tests/contracts/run.sh`) and the codegen drift check pass after the bump.

### Documentation Requirements

- `docs/findings.md`: a Deltas section (matching, outcomes, tolerances, notes, goal scoring).
- `docs/mcp.md`: the `remeasure` tool, how to use it offline (re-export over the same paths), and its place in the prompt.
- `docs/contracts/README.md`: the mix report 0.5.0 row.
- `docs/IMPLEMENTATION.md`: a dated F9 note in §3 and §4.1, and the in-Live result when it's done.

## Success Criteria

- [ ] For every non-masking fault in the suite, removing the fault and re-measuring gives `resolved` for the target finding's key and `unchanged` for every unrelated key, matched by key. A half fix gives `improved`.
- [ ] The delta core's table-driven tests pass at 100% branch coverage, including LOM id remapping and every note code.
- [ ] `remeasure` works from the scripted MCP client test over HTTP and through the shim, and from MCP Inspector. Its output validates against `remeasure-output`.
- [ ] Goal targets are scored before and after, with each outcome covered by a test.
- [ ] The default re-measured report of the 16-track budget set is at most 16 KB.
- [ ] `tests/contracts/run.sh` and the codegen drift check pass after the mix report 0.5.0 bump.
- [ ] analyzer pytest (coverage at or above the baseline), ruff, pyright and `tools/check_third_party.py` pass, and the companion's build and tests still pass with the regenerated types.
- [ ] In Live, after F8: repeated captures of an unchanged section set the noise tolerance, and a known EQ cut on a test set shows the target finding shrinking and unrelated findings within that tolerance. (Developer time in Live.)
- [ ] The Decisions below hold, or any change is recorded here.

## Decisions

The developer pre-approved this feature's planning gates (`kb/start-feature.md` §3). Each decision below is open for review before `/leap-dev`.

1. **What offline `remeasure` measures:** the same files at the paths stored in the report's inputs, read again. The user re-exports the changed stems over the same files first. The snapshot is re-read from `snapshot_path` when one was given, so a snapshot the user updated is picked up, and otherwise is built again from the same paths, which gives the same synthetic LOM ids. The reference is the one stored in the report's inputs, measured again from its path and section, not the session's current reference, so both reports compare against the same thing. The goal and goal targets carry over. The new report is stored with the same inputs, so a re-measure can be re-measured. `remeasure` compares against the report it's given. Passing the original id compares against the original. Not chosen: optional new paths in the input, since that needs an MCP bump and "same section, measured again" is the tool's meaning. *(agent's judgement, pending developer review)*
2. **Fault-suite expectations come first:** a new `tests/faults/expected_deltas.json` lists, per non-masking case, the target key, its outcome after the fix, and any `related` keys that are allowed to move with it (for example, the narrowed master's correlation moves with its width). Every other key must be `unchanged`. It's written before the delta code (TDD), as F5 did with `expected.json`. *(agent's judgement, pending developer review)*
3. **Outcome rules:** an item compares the finding's distance from what it's compared to, `|delta|`, not its raw value, because a finding is a problem in either direction from its target or the reference.
   - Key only in the previous report: `resolved`. Key only in the new one: `new`.
   - Key in both: let `shrink = |delta_before| − |delta_after|`. Within the unit's tolerance (Decision 4) it's `unchanged`. Otherwise it's `improved` when positive and `worse` when negative.
   - `before` and `after` are the finding's `value` in each report, and `change` is `after − before`, as the 0.4.0 schema describes.
   - Matching runs on the full-detail findings (up to 50 per report). A key that fell outside the new report's 50 would read as `resolved`. That's accepted, since 50 is far above the default cap of 12, and recorded in findings.md.
   - Items are ordered by the larger of their two severities, highest first, ties by key ascending, so the biggest problems lead.
   - *(agent's judgement, pending developer review)*
4. **Noise tolerance:** a placeholder per unit, applied to `shrink`: 0.5 for dB, LU and LUFS, and 0.02 for ratios. Offline runs are deterministic, so offline only rounding matters. The in-Live phase captures the same section five times with no change, takes the largest spread of each finding's `|delta|` per unit, and sets each tolerance to the larger of the placeholder and twice that spread. The constants live in the delta module, and changing one bumps `deltas` in `meta.measure_versions` (0.1.0, `placeholder`). *(agent's judgement, pending developer review)*
5. **Track matching across reports (the F5 gap):** before keys are compared, each of the previous report's tracks is matched to a new report's track: the same `lom_id` first, even if renamed, since Live keeps a track's id across a rename. Then, for a track whose id is gone (a reloaded set), the one unmatched new track with the same name, case-sensitive and then case-insensitive. Then, if names are ambiguous, the one with the same name and `index`. Unmatched tracks are left out. The previous report's keys are rewritten with the matched ids, and a `tracks_remapped` note lists each remap. Offline, ids come from the same snapshot or the same paths, so no remap happens. The case matters for F8 and is tested here with hand-built reports. *(agent's judgement, pending developer review)*
6. **Mix report 0.5.0** (fixtures first, then codegen, in Phase 1). All fields optional, so a 0.4.0 report stays valid:
   - `DeltaItem` gains `before_id`, `after_id`, `before_severity` and `after_severity`.
   - `Deltas` gains `notes[]` of `{code, message}`, with codes `versions_differ`, `tracks_differ`, `tracks_remapped` and `inputs_unchanged` (Decision 7), and `goals[]` (Decision 10).
   - The MCP tool schemas don't change: `remeasure-input` already takes a `report_id` and `remeasure-output` is a mix report.
   - *(agent's judgement, pending developer review)*
7. **Comparability notes, not refusals:** deltas are always computed, and a note says why they may mislead. `versions_differ` when any `meta.measure_versions` entry differs, naming them. `tracks_differ` when a track is in only one report. `tracks_remapped` per Decision 5. `inputs_unchanged` when every input file has the same SHA-256 as when the previous report was made, which catches "I forgot to re-export". For that, the store's `inputs.json` gains each file's hash. Inputs stored before F9 have none and get no such note. *(agent's judgement, pending developer review)*
8. **Summary view:** the default `remeasure` output keeps items whose key is in either report's top 12 findings, so at most 24, in the Decision 3 order. The stored report keeps every item, and `get_report(detail=full)` returns them. The 16-track budget test is extended to a re-measured report, with a 16 KB limit. *(agent's judgement, pending developer review)*
9. **MCP and prompt:** `remeasure` is added to the server's `TOOLS` and handled like the others: run in the worker thread, structured output validated against its schema, and a short text summary of the top deltas. Its description says that offline it re-reads the same files, so they must be re-exported first. `advice_rules` gains: after the user says they made a change, call `remeasure` with the report the suggestion was validated against, report each cited finding's outcome by its id in both reports, say "within noise" for `unchanged`, and mention any note. The shim needs no path rewriting, since the input has no paths. *(agent's judgement, pending developer review)*
10. **Goal-target scoring (§6 Q8, deferred to F9 by F6):** `deltas.goals[]` has one entry per `meta.goal_targets` item, in order: `target_index`, `before`, `after`, `change`, `unit` and `outcome` (`toward`, `away`, `unchanged` or `unscored`), with an optional `message`.
    - **Values:** a target's measure is read from the track summary of the named track, or the master track when no track is named (with no master, the target is unscored): `integrated_lufs`, `crest_db`, `width`, `correlation` and `strength_db`, plus `energy_db` with `band_hz`, read as the region energy whose edges contain the band's center.
    - **Outcome:** `increase` and `decrease` compare `change` with the unit's tolerance. `target` compares the distance to `target_value`. `match_reference` uses the matching `reference_delta`, `loudness`, `crest` or `width` finding's `|delta|`, and is `toward` when that finding is `resolved`.
    - **Unscored:** anything else (an unknown measure or track, a missing value, `match_reference` with no reference), with a message saying why.
    - F10's eval scores advice by findings. This scores the user's own goal.
    - *(agent's judgement, pending developer review)*
11. **Offline and in-Live halves:** Phases 1–6 need no Live and no F8. Once they pass, the branch can open a PR for the offline half, with the in-Live success criterion open and a dated note in IMPLEMENTATION.md §3, as F3 and F6 recorded their deferrals. Phase 7 then runs on a follow-up branch after F8 merges, and closes F9. If F8 merges first, Phase 7 runs on this branch. *(agent's judgement, pending developer review)*
12. **CLI:** `mixcompanion analyze` gains `--previous REPORT.json`, which reads a full-detail report written by `analyze --detail full --out`, computes deltas through the same core, and writes them into the new report. A summary report as `--previous` is accepted, with a warning on stderr that its findings are capped at 12. The fault-suite delta tests use the in-process functions, not the CLI, to keep the slow suite from doubling. *(agent's judgement, pending developer review)*
13. **Paused until after F8 (2026-12-19).** The Dec 18 re-plan (PR #8, IMPLEMENTATION.md §3 and ADR-008) orders the work F6b → F6c → F6d → F7 → F8 → F9, so F9 waits for F8. Phase 1 (mix report 0.5.0, commits `7a7c2d9`, `859bf05` and `70f0f56`) landed on `main` through PR #8 by accident. The developer chose to keep it on `main` rather than revert it, so the 0.5.0 delta fields are the base that F6c and F6d build on. Phase 2 isn't started. Before F9 resumes, the Decisions and the plan are reviewed against what F6c and F6d actually ship, starting from the list in [Re-plan Review](#re-plan-review-2026-12-19). *(the developer's decision, 2026-12-19)*

## Re-plan Review (2026-12-19)

What F6c and F6d, as IMPLEMENTATION.md §3 describes them, would change in this design. Listed only. Nothing here is fixed yet, since both features may land differently.

### F6c: Report Fixes and Missing Measures

1. **Owner tracks could break the frozen key.** F6c names the tracks that own most of a master tonal finding's region. If they go into the finding's `tracks`, they enter the key (`<type>:<measure>:<tracks>[:<region>]`). The owners change when the fix works, such as cutting the bass that owned 250 Hz, so a fix would read as `resolved` plus `new` instead of `improved`. F6c should keep owners in a separate field. Otherwise F9's matching (Decision 5, REQ-2) needs a key that ignores them.
2. **New `findings` and measure versions.** The reference delta moves before the loudness match, the transient rule changes, and new measures arrive. Each bumps `findings` or a measure version. Decision 7 only adds a `versions_differ` note. A per-item flag, or a refusal for affected types, may be needed, since an F6b baseline report re-measured after F6c would compare two definitions of the same key.
3. **New units for the tolerance table.** True peak (dBTP), clipping count and loudness range (LU) may need units that Decision 4's table doesn't have. The plan makes an unknown unit raise, so each new unit needs a tolerance first.
4. **The reference-delta fix changes the "related" keys.** With the delta taken before the loudness match, removing `hot_mix` or a boost moves the region deltas too. `expected_deltas.json` (Decision 2) has to be written against F6c's rules, not F5's.
5. **More fault cases.** F6c adds mud near 300 Hz across tracks, a narrow 3 kHz resonance, a buried part, reverb wash and a bass boost under the kick. Decision 2 and plan Phase 4 cover only F5's six non-masking cases. Cases that F6c leaves to F6d produce no finding, so they have no delta to check.
6. **Report size.** Owner tracks and new findings grow the report. Decision 8's 16 KB re-measure budget is 12 KB plus deltas, so it needs re-checking against F6c's report budget.
7. **Goal scoring.** Decision 10's `match_reference` reads the reference findings, so its meaning changes with the loudness-match fix. Its reader table should add F6c's new measures.

### F6d: Investigation Toolkit

1. **Suggestions citing a measurement have no delta.** After ADR-002's amendment, a suggestion may cite only a measurement ID, for example band energy on Bass at 150–500 Hz. F9's deltas are keyed by finding, so such a suggestion couldn't be checked by `remeasure`. F9 would need to re-run the cited measurements on the new capture and report their before and after, for example as `deltas.measurements[]`. That needs a stable key for a measurement (tool plus arguments), which F6d should define, a mix report schema bump, and a store that keeps which measurements each report's conversation made.
2. **The capture folder replaces "re-read the same paths".** F6d stores each analysis as a capture folder with its own copies of the WAVs. Decision 1 (re-read the stored paths after a re-export) and Decision 7's file hashes then become "import the paths again into a new capture folder". Plan Phase 5's `inputs.json` change should be redone on F6d's layout.
3. **Retention.** §6 Q20's retention rule may delete the previous capture. Finding deltas need only the previous report. Re-running cited measurements needs the previous capture's audio or its stored measurement results, so retention must keep whatever F9 compares against.
4. **Masking is a tool, not a finding.** F5b is absorbed into F6d, so masking findings never come back to reports. The masking case that Decision 2 and plan Phase 4 defer to F5b goes away. Its check, if any, is a measurement delta (item 1).
5. **The prompt is rewritten.** Decision 9's `advice_rules` addition has to fit F6d's investigation playbooks: after a change, `remeasure` and re-run the measurements the suggestion cited.
6. **MCP schemas change.** Decision 6 assumed MCP tools stay at 0.2.0. F6d bumps them for measurement IDs, and `remeasure` might gain an option to replay measurements.
7. **Goal scoring could use the tools.** Decision 10 reads six measures from track summaries, and `energy_db` only at a whole region. F6d's band energy tool takes any track, range and section, so goal targets could be scored by calling it, with fewer `unscored` results.
8. **Plots.** A before/after overlay from F6d's plot tool could go with the deltas. This is optional, and its size counts against §6 Q21's result budget.

### Other Re-plan Effects

- **Decision 11's split loses its reason.** F9 now starts after F8, so Phase 7 can run on this branch in sequence. No offline-only PR is needed.
- **The F7 conflict risk goes away.** F7 resumes after F6d and merges before F9, so F9 rebases onto its `snapshot` tool and schemas instead of racing them.
- **Claude Code is the only client.** The shim tests stay, since they exist, but nothing needs checking in Claude Desktop. The Windows deferral (Dependencies) is no longer due.
- **Phase 1 is on `main`.** F6c and F6d build on mix report 0.5.0, so their bumps start at 0.6.0.

## Dependencies

- **F5 (hard, merged):** the frozen key, the rules, the regions and the fault suite with its size-0 faults.
- **F6 (hard, merged):** the report store with inputs, snapshot and mix loudness, the service, the server, the shim and the `advice_rules` prompt.
- **F8 (soft, not started):** `listen` and its capture path, needed for REQ-11 and the in-Live success criterion (Phase 7). If F8 stays unmerged, the offline half merges and Phase 7 waits (Decision 11).
- **F7 (in progress, parallel):** registers the `snapshot` tool in the same `TOOLS` tuple and server module, and bumps the snapshot and device-protocol schemas. F9 bumps only the mix report. The conflicts expected are a one-line `TOOLS` merge and `generated/`, which is resolved by rerunning `tools/codegen.sh`, never by hand.
- **F5b (not started):** masking is off in reports, so the masking fault case isn't re-measured here. F5b adds it to `expected_deltas.json` when it turns masking back on.
- **F6 Windows deferral:** `serve` and `mcp` exit 1 on Windows. The `remeasure` service and in-process server tests run there, and the daemon and shim tests skip, as in F6.
- **§6 Q8:** resolved in F6. F9 scores against it (Decision 10).

## Open Questions

None block the offline half. Passed on:

- **Live repeatability (Phase 7):** if the spread between unchanged captures is larger than a typical EQ move, the tolerance would hide real changes. Phase 7 reports the spread, and a large one becomes an F8 capture issue, not an F9 tolerance.
- **Automation in Live:** a section with automated parameters isn't "unchanged" between passes. F8 decides how automation is handled (§6 Q3). F9 assumes none on the test set.

## Constraints

- Hard rules in `CLAUDE.md`: the product never writes to the Live set, the LLM never sees raw audio, every suggestion cites a finding and passes the validator, `schemas/` is the source of truth and generated code isn't hand-edited, and every measurement keeps `status: placeholder`.
- `analyzer/` stays on Python 3.12+ with uv, pyright strict and ruff.
- `leap/` is a submodule and isn't edited.
- Developer time in Live is needed only for Phase 7, which is shared with F3 Phase 4, F7, F8 and the Windows checks.

## Assumptions

- The fault suite's clean mix equals each fault at size 0 (tests/faults README), so "fix applied" is exact offline.
- The store's full-detail report holds up to 50 findings, enough to match keys for a 16-track set.
- F8 exposes a capture function that takes a stored section and returns tracks and a snapshot, which `remeasure` can call as it calls `run_analysis` offline. Phase 7 adapts to F8's real API.

## Out of Scope

- `listen` and the capture path (F8). F9 calls them.
- A masking delta case (F5b).
- Advice-quality scoring and the simulated apply in the eval (F10).
- Agent-applied changes and an "apply" button (ADR-001).
- Probed reference tracks (after F8, §6 Q9).
- Store cleanup and authentication on the daemon (F12).
