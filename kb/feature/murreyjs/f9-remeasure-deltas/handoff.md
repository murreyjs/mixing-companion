# F9 Re-measure and Deltas Handoff

**Date:** 2026-12-19

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f9-remeasure-deltas`, pushed to `origin`, tracking it.
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-3`.
- **Last commit before this handoff:** `b9998e2` (doc(workflow): pause f9 after f8 and review it against the re-plan).
- **Base:** `origin/main` at `0446c9b` (PR #8, the Dec 18 re-plan) is merged in, as a fast-forward.

## Current Status

**F9 is paused until after F8** (goals.md Decision 13). The re-plan orders the work F6b → F6c → F6d → F7 → F8 → F9.

- **Planning:** goals.md (`2c5ab72`) and plan.md (`f46311e`) are committed.
- **Phase 1 (mix report 0.5.0) is done:** RED `7a7c2d9`, GREEN `859bf05`, and its criterion checked off in `70f0f56`. Those commits reached `main` through PR #8 by accident, and the developer chose to keep them there.
  - The schema adds the optional `DeltaItem` fields `before_id`, `after_id`, `before_severity` and `after_severity`, plus `Deltas.notes[]` and `Deltas.goals[]`.
  - The new enums are named `$defs` (`DeltaNoteCode`, `GoalOutcome`), so the existing generated name `Code2` that `validator/rules.py` imports didn't change.
- **Phase 2 isn't started.** `report/build.py`'s `SCHEMA_VERSION` is still 0.4.0.
- **The review is in goals.md:** the "Re-plan Review (2026-12-19)" section lists what F6c and F6d would change in F9's design. It's a list only. plan.md isn't revised yet.

## Tests State

At Phase 1 GREEN, before the re-plan merge, which changed only docs:

- analyzer pytest: 1334 passed, 1 skipped, 5 xfailed; coverage 99.42%
- `tests/contracts/run.sh`: Python, TypeScript and C++ pass
- ruff, ruff format and pyright: clean
- companion build ok, 242 tests pass

## Stash and Pending Edits

None. The working tree is clean, and there is no stash for this feature.

## Next Actions

1. Wait until F6b, F6c, F6d, F7 and F8 have merged. Then merge `origin/main` into this branch.
2. Walk through goals.md "Re-plan Review" against what F6c and F6d actually shipped. The most urgent points:
   - F6c's owner tracks must stay out of the finding key.
   - Suggestions that cite only a measurement ID have no finding to take a delta from, so F6d's measurement IDs need re-running on the new capture.
   - F6d's capture folder replaces Decisions 1 and 7.
3. Revise the Decisions and plan.md to match, and drop Decision 11's offline/in-Live split. Get the developer's approval for the revisions.
4. Resume with `/leap-dev Phase 2` (the delta core), with mix report bumps above whatever F6c and F6d have reached by then.
