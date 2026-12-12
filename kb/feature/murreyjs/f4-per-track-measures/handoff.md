# F4 Per-Track Measurements Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-11

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f4-per-track-measures` (local only, not pushed)
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`
- **Last commit:** `72a7246` feat(workflow): establish implementation plan for f4-per-track-measures
- **Base:** `main` at `7efbe61`

## Current Status

- `kb/start-feature.md` was applied to F4 with standing approval: the preflight passed and `/leap-start` ran unattended.
- `goals.md` is committed (`257b45e`). Its 14 Decisions are marked *(agent's judgement, pending developer review)*.
- `plan.md` is committed (`72a7246`): 8 phases, and none needs time in Live.
- No implementation code has been written yet. Phase 1 hasn't started.

## Tests State

- No code changes, so the analyzer and contract suites are as they are on `main`.
- `check-md` passes on `goals.md` and `plan.md`.

## Stash and Pending Edits

- No uncommitted changes and no stashes.

## Risks Found While Planning

- **F3 dependency conflict:** the unmerged `murreyjs/f3-probe-raw-capture` branch adds numpy, soundfile and hypothesis to `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md`, and F4 adds the same packages. Before Phase 1, check whether F3 has merged. Resolve `uv.lock` by rerunning `uv lock`, not by hand.
- **Report size (F5):** with 31 bands × 16 tracks in every track summary, a report is about 30 KB, above the §4.1 budget. F5 may need to move band energies into the full-detail report.
- **Track names for F3 captures:** F3's WAVs are named by probe UUID, so the track names in a report on them are UUIDs until F8's `probe_map` maps probes to tracks.
- These three risks aren't in `kb/start-feature.md` Appendices A and B yet. Suggested additions.

## Next Actions

1. The developer reviews the goals.md Decisions and overrules any of them before development starts.
2. Optionally add the risks above to `kb/start-feature.md` Appendices A and B.
3. Check whether F3 has merged, and rebase onto `main` if it has.
4. Run `/leap-dev Phase 1`: fixtures and schema for the mix report 0.2.0 bump, then `tools/codegen.sh`, dependencies, `audio.py`, the measurement registry, the golden harness and `tools/gen_golden.py`.
