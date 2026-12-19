# F7 Companion Session Snapshot Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-19

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f7-companion-session-snapshot`, pushed to `origin` on 2026-12-19. 48 commits ahead of `main` before this handoff.
- **Last commit before this handoff:** `229cd63` (the re-plan docs).
- **CI:** the first run on the branch (run 50529184012) was queued at push time. Its result is unknown.

## Current Status

- **F7 is parked** after the Dec 18 re-plan. It resumes after F6d (goals.md Decision 16). Don't start new F7 work until then.
- **Phase 5:** all four TDD cycles are committed. The 5d GREEN hasn't been reviewed, and Phase 5's four success criteria in `plan.md` are unticked.
  - **5c:** `e0a4250` GREEN. Patch fixtures now sit in `fixtures/patches/<tree>/<case>.{patch,new}.json`, and each case's base is `fixtures/lom/<tree>.expected.json`.
  - **5d:** `89b05d2` RED, `ead764a` GREEN. Observers are kept by scope (the set's, or one track's).
    - A device-level change (the device list, a device's name, latency or parameter list, a rack's chains, a chain's devices, an inner device's latency) drops that track's observers. The flush then releases them and re-reads the track in slices with `startTrackRead`, registering new ones.
    - A track or return list change does the same for the whole set.
    - `D7.flush_slow` sums the flush's slices.
- **Merge:** `feb7adf` merged `origin/main` (F5, F6, F9 and the re-plan).
  - Conflicts kept both sides: the analyzer dependencies, ADR-007's update beside ADR-008, and the contracts README version rows.
  - `uv.lock` was re-resolved, and the bundled `snapshot-output` schema was regenerated.
- **Docs (`229cd63`):**
  - goals.md: Decisions 16 (parked), 17 (locators) and 18 (Claude Code is the only client, and `snapshot` serves F6d). Also REQ-16, a locator success criterion, REQ-14 and Decision 12 updates, and the F6 and F6d dependencies.
  - plan.md: a parked note, a new Phase 5b (locators), and updates to Phases 6, 8 and 9.
  - `docs/IMPLEMENTATION.md` §3: both F7 notes now say "partway through Phase 5".
  - `phase-5.md`: status set to parked.

## Tests State

- **Companion (after the merge):** 409 tests, 408 passed, 1 skipped. Lint, typecheck, build and `check:es5` are clean.
- **Analyzer:** 1363 passed, 1 skipped, 5 xfailed, with 99.42% coverage. Ruff, ruff format and pyright are clean.
- **Contracts:** `tests/contracts/run.sh` passes, including codegen drift. `tools/check_third_party.py` passes.
- **Not run:** the probe's Catch2 tests and pluginval. The merge didn't touch `probe/`.

## Pending Edits

- None uncommitted. No stashes.
- **Local only:** MC Probe 0.1.1 in `~/Library/Audio/Plug-Ins/VST3/`, and the ignored Live sets and captures.

## Next Actions

1. Check CI run 50529184012. If AU pluginval passes, tick Phase 2's second box in `plan.md` with the developer's approval.
2. When F7 resumes (after F6d), run `/leap-resume`, then get the developer's review of the 5d GREEN (`git show ead764a`) and of Phase 5's success criteria. Tick them once approved.
3. Confirm Decision 17's locator shape against F6d's `section` input, then run Phase 5b with `/leap-dev`. Check whether snapshot 0.2.0 has left this branch before choosing 0.2.0 or 0.3.0.
4. Continue with Phases 6–9. `main` now has F6's server layout, so Phase 6 builds on it, and Phase 9 registers `snapshot` (Decision 18).
5. Follow-up, not scheduled: re-sign the probe after `moduleinfo.json` is written (probe CMake).

## The Agent Needs You

- **Review the 5d GREEN** and Phase 5's success criteria when F7 resumes.
- **Confirm Decision 17's locator shape** once F6d fixes its `section` input.
