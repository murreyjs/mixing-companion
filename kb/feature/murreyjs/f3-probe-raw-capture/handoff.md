# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-09

---

## Active Branch & Last Commit

- Branch: `murreyjs/f3-probe-raw-capture`, created from `main` at `fb6798f` (merge of PR #3). It holds only this handoff; F3 hasn't started.
- F3 has no `goals.md` or `plan.md` yet. `/leap-start` writes them in this folder.

## Current Status

- **F2 Contracts v0** merged as PR #2 (`63f5567`). The completion summary and PR description are in `kb/feature/murreyjs/f2-contracts-v0/`.
- **CI fix** merged as PR #3 (`fb6798f`). It made three changes:
  - pinned `astral-sh/setup-uv` to `v10.4.2`, since there's no floating `v10` tag
  - fixed the import order in `analyzer/tests/contracts/test_probe_frames.py`
  - bounded parallel builds
- **Why the parallel limit matters:** a bare `cmake --build --parallel` is unbounded `make -j` on macOS. It made the macOS probe build take 1.4–2 hours, compared with 6 minutes now. Always give `--parallel` a number.
- **CI on the PR #3 branch:** all 9 jobs green (run `47187823554`).
- **CI on `main` at `fb6798f`** (run `48395934018`): 7 jobs passed.
  - The two macOS jobs were cancelled because GitHub had no macOS runner capacity; our code didn't cause it.
  - The failed jobs were re-run on 2026-12-09, and the result wasn't checked.
- The root README "Status" section now says F1 and F2 are done and F3 is next.

## Tests State

All pass locally and in CI on the PR #3 branch:

| Check | Result |
| --- | --- |
| Analyzer pytest | 374 passed, coverage 98% |
| Companion `npm test` | 213 passed |
| `tests/contracts/run.sh` | passes (Python, TypeScript, C++) |
| Probe build, pass-through test, pluginval strictness 5 | pass (VST3; AU on macOS) |
| clang-format, `check_third_party.py`, tools tests | pass |

## Stash/Pending Edits

- None. No uncommitted changes and no stashes.

## Next Actions

1. Run `/leap-resume`.
2. Check that the re-run of `main` CI run `48395934018` went green: `gh run view 48395934018`. If the macOS jobs were cancelled again for runner capacity, re-run them; it's not a code problem.
3. Run `/leap-start` for F3. Its spec is `docs/IMPLEMENTATION.md` §3 F3:
   - **Goal:** probes on several tracks in Live stream time-stamped audio to a receiver that writes aligned WAVs.
   - **Done when:**
     - Two probes fed the same click align within a stated tolerance, checked by cross-correlation.
     - Capture survives loop wrap, tempo changes and buffer-size changes.
     - It runs in Live on macOS and Windows.
     - The harness host test passes in CI.
   - **Resolve in F3:**
     - probe-to-track identity
     - latency compensation across chain positions
     - socket vs shared memory (§6 question 4)
   - **Fallback:** a Max for Live `plugin~` probe (ADR-003).
4. While planning F3, check with the developer:
   - that they have Live 11 Suite on both macOS and Windows for the in-Live checks
   - which alignment tolerance F3 should state
5. Build on F2's contracts: `probe/src/Protocol.h` (sender), `analyzer/src/mixcompanion/contracts/probe_frame.py` (receiver) and `schemas/probe-protocol/v0/PROTOCOL.md`. The audio thread must stay free of allocation, locks and I/O, and pass-through must stay bit-exact (CLAUDE.md).
