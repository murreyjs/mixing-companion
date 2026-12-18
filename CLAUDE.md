# CLAUDE.md

Monorepo for the AI Mixing Companion: JUCE probe (`probe/`), Max for Live companion device (`companion/`), Python analyzer + MCP service (`analyzer/`), shared JSON Schema contracts (`schemas/`).

## Source of truth

Read `docs/IMPLEMENTATION.md` before planning any feature. The docs were written PRD → ADR → Implementation Guide. On any conflict, the later one wins:

1. `docs/IMPLEMENTATION.md`
2. `docs/ADR.md`
3. `docs/PRD.md`

IMPLEMENTATION.md §7 lists the known PRD/ADR mismatches. Don't build to PRD or ADR text that §7 or a dated "Superseded" note marks as replaced (e.g. AbletonOSC bridge, Max for Live capture device per track, in-Live chat panel).

The docs in `docs/` are canonical; edit them here. The Claude Docs originals are frozen.

## Hard rules from the architecture

- The product never writes to the Live set. The only commands that touch Live are play, stop and set loop, and the device rejects anything outside the IMPLEMENTATION.md §4.3 list (ADR-001, ADR-004).
- Target setup is Live 11 Suite with its bundled Max 8. Companion code in `[js]` compiles to ES5 (ADR-007); revisit before F7.
- Measurements are prototyped in Python first. The Python version and its golden tests are the spec for any native port (ADR-005).
- The LLM never sees raw audio; derived plots (spectra, spectrograms) are allowed. Every suggestion must cite a finding or measurement ID and pass the validator (ADR-002, amended Dec 18, 2026; ADR-008).
- Claude Code is the only v1 client. The product is a personal tool; F11 and F12 are deferred (IMPLEMENTATION.md §3).
- The probe's audio thread does no allocation, locks or I/O. Pass-through must be bit-exact.
- `schemas/` is the single source of truth for contracts. Generate pydantic and TS types from it; don't hand-edit generated code.
- Every measurement carries `status: placeholder` until the listening experiment validates it.
- Golden audio is generated from a fixed seed. Don't commit third-party datasets (MUSDB18, MedleyDB, Mixing Secrets), or the developer's own eval mixes in `data/eval/` (F6b).

## LEAP workflow

This project adopts the **Literate (Extended-by-Agent) Programming (LEAP)** methodology. LEAP lives in `leap/` (git submodule; don't edit it). Run `tools/setup-leap.sh` after cloning.

- Workspace skills (`leap-start`, `leap-dev`, `leap-pr`, `leap-handoff`, `leap-finish`, `leap-resume`): activate and follow them for managing feature lifecycles, TDD, and phase reviews.
- Feature docs go in `kb/feature/<username>/<feature-name>/`. LEAP's own templates and guides (`template-*.md`, `best-practices-*.md`, `guide-*.md`) are in `leap/kb/`.
- `docs/IMPLEMENTATION.md` stays the source of truth, and the hard rules above win over LEAP guidance. Project LEAP settings: `kb/leap-settings.md`.
