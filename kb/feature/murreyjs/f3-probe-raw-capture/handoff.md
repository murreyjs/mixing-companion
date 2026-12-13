# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-13

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **HEAD before this handoff:** `6249a2f` (Phase 6 criteria ticked).
- **Push state:** everything up to `6249a2f` is pushed. This handoff commit is local until the next push.

## Current Status

- **Phases 1–6:** done. Every box in `plan.md` is ticked. The 8 success criteria in `goals.md` are still unticked and wait for review at `leap-finish`.
- **Phase 6 commits:**
  - `e976554`: the docs.
    - `probe/README.md`: Install, how capture works, the ctest suites, and the harness and e2e test. The click-test steps were corrected, since Live hides Probe ID.
    - `analyzer/README.md`: a Capture section covering the CLI, the options, alignment, latency, `capture.json` fields and `measure_alignment.py`.
    - `PROTOCOL.md`: dated notes on the transport and on Live 11's tempo-dependent `time_in_samples`, and that Live 11 hides Probe ID.
    - `docs/IMPLEMENTATION.md`: a dated F3 update and dated §6 answers to Q1, Q2, Q4 and Q5. The bold group labels in §6 and §7 became `###` headings for the linter.
    - Root `README.md`: Status now reads F3 done, F4 next.
    - `plan.md`: the Phase 5 deviations are recorded.
  - `02a0488`: the `playHead` local in `PluginProcessor.cpp` was renamed to `host` (MSVC C4458).
  - `6249a2f`: the Phase 6 boxes were ticked.
- **For the `goals.md` review:**
  - The identity criterion is met through its "failure recorded with the next option" clause. Live 11 hides Probe ID, and the next option, making it automatable, is owned by F7.
  - The in-Live checks were run on macOS only. Windows is deferred under Decision 9, and AU is deferred to F12.

## Tests State

| Check | Result |
| --- | --- |
| CI run 49134004465 on `02a0488` | all 10 jobs green |
| Probe ctest | 3 of 3 pass |
| `tests/e2e/capture.sh` | both scenarios pass |
| clang-format, clang-tidy | clean (17 files) |
| Analyzer pytest | 467 pass, 98% coverage |
| ruff, pyright | clean |
| `tools/tests` | 30 pass |
| `tests/contracts/run.sh`, third-party check | pass |
| pluginval at strictness 5 (VST3) | SUCCESS |
| `check-md` on changed docs and `kb/` | clean |

## Stash/Pending Edits

None. The working tree is clean.

## Next Actions

1. Run `/leap-resume`, then `/leap-finish`.
2. At `leap-finish`, review the 8 `goals.md` success criteria with the developer, write `completion-summary.md`, and tick the criteria the developer approves.
3. Optional: fix the 12 `check-md` violations in `docs/ADR.md`, which date from before F3.
4. Then run `/leap-pr` to draft the PR description.
