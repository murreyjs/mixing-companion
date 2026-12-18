# F7 Companion Session Snapshot Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-17

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f7-companion-session-snapshot`, not pushed yet (no upstream). 42 commits ahead of `main` with this handoff.
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`. Open the next session there: the 5c GREEN is only in this working tree.
- **Last commit before this handoff:** `6981c5f` (5c RED).

## Current Status

- **Phase 5** is split into four TDD cycles in `phase-5.md`, which also records the choices the plan left open.
  - **5a, the diff:** done (`2fb7dc6` RED, `351a491` GREEN). `src/lom/diff.ts`, with an optional base path.
  - **5b, the probe map:** done (`2163c67` RED, `a9ed453` GREEN). `src/lom/probes.ts` builds the map from a snapshot alone. The reader logs probes inside racks.
  - **5c, value observers and the flush:** RED committed (`6981c5f`). The GREEN is written and green but **not committed**: it waits for the developer's review.
  - **5d, structural changes:** not started.
- **The 5c GREEN in the working tree:**
  - `src/lom/observe.ts` (new): the `Watcher` the reader calls in the step that reads each object, and `Observation`. Registration callbacks arrive with `registering` set and are ignored. `D7.callback_rate` is counted here.
  - `src/lom/device.ts`: the flush, 100 ms after the first change. It diffs only the parts it re-read against the last sent copy. A track header change diffs every track, since names appear in `group_parent` and sends. It sends the probe map when the entries change, and reports `D7.flush_slow`.
  - `snapshot.ts` exports its set, routing, switch, name and group reads. A track's routing, mute and solo now come from its header step.
  - Also changed: `readonly.ts` (observer calls), `max-live.ts` (`observe`, `Task` delay), `max.d.ts`, `diagnostics.ts` (minute timer), `messages.ts` (`encodePatch`), `main.ts` (log to `post`).
  - `companion/fixtures/patches/`: 15 cases, 45 files, 540 KB, written with `UPDATE_PATCH_FIXTURES=1 npm test`.
- **Open question for the developer:** each fixture case's `old` file repeats the 13 KB small-mixed snapshot. The alternative is a base name plus `patch` and `new` per case, which saves about 190 KB.

## Tests State

- **Companion (with the uncommitted GREEN):** 366 tests, 365 passed, 1 skipped. Lint, typecheck, build and `check:es5` are clean.
- **At `6981c5f` alone:** 36 failures, all the 5c RED tests.
- **Not re-run this session:** contracts, analyzer, probe and third-party checks. Nothing outside `companion/` and `kb/` changed.

## Pending Edits

- **Uncommitted:** the 5c GREEN (11 paths under `companion/`). No stashes.
- **Local only:** as before, MC Probe 0.1.1 in `~/Library/Audio/Plug-Ins/VST3/` and the ignored Live sets and captures.

## Next Actions

1. Run `/leap-resume`.
2. Present the 5c GREEN for review (`git diff` and the 15 patches in `companion/fixtures/patches/*.patch.json`). Get the developer's answer on the fixture layout, then commit as `feat(companion): observe values and flush patches (TDD GREEN)` and tick 5c in `phase-5.md`.
3. Start 5d RED with `/leap-dev`. It covers structural changes:
   - Observe the track lists, each track's devices, each device's parameters, latency and name, and racks' chains, their device lists and inner latencies.
   - Re-read a track in slices and re-register its observers. This needs per-track observer scopes in `Observation`, since it now keeps one flat list, and a single-track reader in `snapshot.ts`.
   - A track list change re-reads everything.
   - Patch cases (with fixtures): add, remove and reorder a device; add and remove a track; latency changes, including a chain inside a rack. A new `probe_map` follows a latency change.
   - Watch for this: observer places hold track and device positions, so any structural change must re-register before the next value flush.
4. Still waiting: a push decision. Once CI's AU pluginval passes, tick Phase 2's second box.
5. Follow-up, not scheduled: re-sign the probe after `moduleinfo.json` is written (probe CMake).

## The Agent Needs You

- **Review the 5c GREEN** and answer the fixture-layout question.
- **A push decision.**
- **Review at each RED and GREEN halt** in 5d.
