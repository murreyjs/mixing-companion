# LEAP Settings

**Purpose:** Project-specific LEAP configuration for the Mixing Companion.<br>
**Template:** `leap/kb/template-leap-settings.md`

---

## LEAP Compliance Target

**Current Target:** Level 1 (Essential)

**Rationale:** Adopt the core loop (goals, plan and completion summary per feature branch) without duplicating the design docs in `docs/`.

## Test Coverage Requirements

Level 1 baseline: 50% or the project minimum, whichever is higher. Each feature's "Done when" criteria in `docs/IMPLEMENTATION.md` §3 are the real bar.

## Project-Specific Conventions

- `docs/IMPLEMENTATION.md` is the source of truth. On any conflict with `kb/`, it wins.
- `kb/` holds only LEAP workflow files: feature goals, plans, phase docs, handoffs, completion summaries and PR descriptions.
- Architecture decisions stay in `docs/ADR.md`, not `kb/adr/`.
- The hard rules in `CLAUDE.md` take precedence over LEAP guidance.
