# F7 Companion Session Snapshot Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-14

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f7-companion-session-snapshot`, not pushed yet (no upstream).
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`. Open the next session there.
- **Last code commit:** `42e6303` (Phase 2 GREEN). This handoff commit follows it.

## Current Status

- **Phase 1 is done and checked off** (`8ed5a36` to `c1e9061`, boxes in `d154e86`).
  - Snapshot 0.2.0 adds `Device.latency_samples`. Device protocol 0.2.0 adds `probe_tag`, `chain_index` and `latency_offset_samples` to `probe_map` entries, and makes `probe_instance_id` optional.
  - The tag-or-UUID rule is `if`/`then`, not the planned `anyOf`, so codegen gives one entry type per language (`docs/contracts/README.md`). Ajv strict mode needs `probe_instance_id: true` under `then.properties`.
  - ADR-007 has its dated F7 note. `websockets`, `ws`, `ajv` and `ajv-formats` are runtime dependencies with `THIRD_PARTY.md` rows.
  - `npm run build` makes `dist/link/link.js`. `ws`'s `bufferutil` and `utf-8-validate` stay runtime requires on purpose: `ignoreTryCatch: "remove"` breaks `ws`'s JavaScript fallback.
- **Phase 2 is done** (`5afae33` RED, `42e6303` GREEN). Probe ID is automatable, and the probe is at 0.1.1. The first box is checked.
  - The second box (pluginval and harness) is still open. The VST3 pluginval and the harness test passed locally. AU pluginval was skipped to avoid overwriting the installed probe component; it runs in CI on the first push.
- **Phase 3 hasn't started.** It needs the developer in Live 11.

## Tests State

All green at `42e6303`:

- **Contracts:** `tests/contracts/run.sh` passes in Python, TypeScript and C++.
- **Analyzer:** 860 passed and 1 skipped (98.80% coverage). ruff, ruff format and pyright are clean.
- **Companion:** 236 passed and 1 skipped (the Node 16 run, opt-in with `MIXCOMPANION_NODE16`). typecheck, lint, build and `check:es5` pass.
- **Probe:** ctest passes 3 of 3, and the e2e capture (`loop-live`, `span-exact`) is ok. VST3 pluginval at strictness 5 passes. check-format and check-tidy are clean.
- `check_third_party.py` and `check-md` pass.

## Pending Edits

- None. No stashes. `probe/build/` and `companion/dist/` are local build output (ignored).

## Next Actions

1. Run `/leap-resume`.
2. Push the branch (ask first) so CI runs AU pluginval, then check Phase 2's second box.
3. Prepare Phase 3 offline: the spike patch in `tests/live/spikes/` (`[js]` and `[node.script]` scripts) for the seven checks in plan.md, a `phase-3-results.md` skeleton, and step-by-step instructions. Install the 0.1.1 VST3 from `probe/build/MCProbe_artefacts/Release/VST3/` for the identity check.
4. Run Phase 3 with the developer in Live 11 on macOS, master muted. Record the results and take each Decision point to the developer.
5. If Live time has to wait, Phase 6 (Python service side) depends only on Phase 1 and can run first.
6. At each phase boundary, check whether F6 has merged. If so, rebase, rerun `tools/codegen.sh`, and resolve `uv.lock` with `uv lock`.

## The Agent Needs You

**Phase 3 can't run without you.** It's a spike in Live 11 on macOS: the agent prepares the patch and the steps, but you load them in Live, run the seven checks with the master muted, and confirm or change Decisions 2, 5, 6, 7 and 8. Plan for a session in Live, with a large test set (at least 32 tracks and 150 devices) and a VST2 and a VST3 plug-in at hand.
