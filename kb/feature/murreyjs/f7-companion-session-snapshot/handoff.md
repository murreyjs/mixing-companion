# F7 Companion Session Snapshot Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-16

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f7-companion-session-snapshot`, not pushed yet (no upstream). 24 commits ahead of `main`.
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`. Open the next session there.
- **Last commit before this handoff:** `c1ecc60` (Phase 3 closed, decisions folded into the plan).

## Current Status

- **Phases 1–3 are done.** Phase 2's second box (pluginval and harness) still waits for AU pluginval in CI on the first push.
- **Phase 3 results:** `phase-3-results.md`, with all seven checks recorded. The spike lives in `tests/live/spikes/` (throwaway; `*.amxd`, `out/` and `companion.js` are ignored).
- **Decisions after Phase 3** (all approved by the developer, see goals.md):
  - 2 and 6 confirmed. `PluginDevice` is reported as `vst3`. Routing is read from `JSON.parse(raw)[property].display_name`. The master has no routing, mute or solo.
  - 5 changed: a rack's latency is its longest chain's total. Live reports 0 on the rack itself.
  - 7 refined: sliced `Task` work, callback values with `str_for_value` on the observer's own object, and no timer fallback.
  - 8 changed: chunks of at most 8,192 UTF-16 code units (Max caps a message string at 32,767 bytes).
  - 15 added: assumption checks. A `diagnostic` message in device-protocol 0.2.0, `diagnostics.jsonl`, `mixcompanion session diagnostics`, and 13 checks spread over Phases 4–7.
- **plan.md** Phases 4–8 already carry these changes.

## Tests State

- No product code changed since `42e6303`, so the state is unchanged: all green. Contracts pass in Python, TypeScript and C++. The analyzer has 860 passed and 1 skipped (98.80% coverage). The companion has 236 passed and 1 skipped. The probe passes ctest 3 of 3, e2e capture and VST3 pluginval. Format, lint and type checks are clean.

## Pending Edits

- None. No stashes.
- **Local only:** MC Probe 0.1.1 is installed in `~/Library/Audio/Plug-Ins/VST3/`, re-signed ad hoc. The developer's Live sets are `f7-p3-small.als` and `f7-p3-large.als`, and the captures are in `captures/f7-p3*` (ignored).

## Next Actions

1. Run `/leap-resume`.
2. Ask the developer before pushing the branch. Once CI's AU pluginval passes, check Phase 2's second box.
3. Start Phase 4 with `/leap-dev`. It covers the Live API interface, the read-only wrapper, the fake LiveAPI and trees (including a two-chain rack, the wrapped routing JSON and the master's missing properties), the sliced full read, and the diagnostics plumbing (the `diagnostic` schema and fixtures in device-protocol 0.2.0, then codegen, then `src/lom/diagnostics.ts`) with Phase 4's six checks. TDD: RED, then GREEN.
4. Follow-up, not scheduled: the probe build signs before it writes `Resources/moduleinfo.json`, so `codesign --verify` fails on the bundle. Live then skips it without logging anything. Fix the order with a post-build re-sign in the probe's CMake, and check whether CI's pluginval is affected.

## The Agent Needs You

- **A push decision** (Next Action 2).
- **No time in Live** until Phase 8.
