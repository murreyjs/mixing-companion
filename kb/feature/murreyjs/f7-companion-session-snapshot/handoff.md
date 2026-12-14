# F7 Companion Session Snapshot Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f7-companion-session-snapshot`, based on `main` at `f986c34` (F3 and F4 merged).
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`. Open the next session there, not in the main checkout.
- **Last commit before this handoff:** `deac536` (plan). Goals: `435e889`.

## Current Status

- Planning is done. [goals.md](goals.md) and [plan.md](plan.md) are committed, and the developer approved both and all 14 Decisions on 2026-12-13.
- No implementation code is written. No phase has started.
- F6 isn't merged and has no branch, so MCP `snapshot` registration is expected to move to F6 (goals.md Decision 12).

## Tests State

- Not run this session, since nothing but `kb/` changed. The base (`main` at `f986c34`) passed the full local check list at F4's close (analyzer 755 passed and 1 skipped at 99.69% coverage, contracts, companion 215 tests).

## Pending Edits

- None. No stashes. This commit holds the Decision approval markers in goals.md and this file.

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 1`: schema bumps (snapshot 0.2.0 `latency_samples`; device-protocol 0.2.0 `probe_map` with `probe_tag`, `chain_index`, `latency_offset_samples`, optional `probe_instance_id`), fixtures first, then `tools/codegen.sh`. Also the ADR-007 dated note, the dependencies (`websockets`; `ws`, `ajv`, `ajv-formats` and the rollup plugins) with `THIRD_PARTY.md` rows, and the link bundle.
2. Phase 2 (automatable Probe ID) has no dependencies and can run next or alongside Phase 1.
3. Before Phase 3, schedule time in Live 11 on macOS with the developer (spike: identity, latency, plug-in format, `[js]` bundle load, message size, §6 Q12 cost). Phase 6 (Python service side) needs only Phase 1, so it can fill the wait.
4. At each phase boundary, check whether F6 has merged. If so, rebase and rerun `tools/codegen.sh`, and resolve `uv.lock` with `uv lock`.
