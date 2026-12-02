# F1 Foundations Goals

**Author:** Joseph Murrey<br>
**Date:** 2026-12-01

---

## Executive Summary

F1 gives the monorepo working skeletons for all three components (analyzer, companion device, probe), a CI pipeline that builds and tests them on every push, and a `THIRD_PARTY.md` that records every dependency's license. It has no product behavior. Every later feature (F2 contracts onward) builds on these build and test paths, and the probe has to build on macOS and Windows from the start so signing and platform surprises show up early (`docs/IMPLEMENTATION.md` §1, CI row).

**Spec:** the goal, "Touches" and "Done when" criteria of [F1 in `docs/IMPLEMENTATION.md` §3](../../../../docs/IMPLEMENTATION.md#f1-foundations). This file doesn't restate them; on any conflict, §3 wins. Repo layout follows §2 and technology choices follow §1.

## Objectives

1. Meet every F1 "Done when" criterion in §3.
2. Put each component's skeleton where §2 says it goes, so later features add code without moving files.
3. Record the decisions §3 leaves open (see Decisions below).

## Requirements

### Functional Requirements

- REQ-1: Analyzer skeleton under `analyzer/`, set up per §1 (Python 3.12+, uv) and §2 (`src/mixcompanion/`, `tests/unit/`).
- REQ-2: Companion skeleton under `companion/`, with a TS build per §1 and ADR-007: `src/lom/` compiles to ES5 for `[js]`, `src/link/` compiles for Node for Max. Per ADR-007, the build also checks that the `[js]` output is ES5.
- REQ-3: Probe skeleton under `probe/`: an empty pass-through JUCE 8 plug-in built with JUCE's CMake API, VST3 on both OSes and AU on macOS (§1, ADR-003).
- REQ-4: A GitHub Actions workflow in `.github/workflows/` covering the CI parts of §3's "Done when".
- REQ-5: `THIRD_PARTY.md` filled in per §3's "Done when", keeping the existing LEAP row.

### Non-Functional Requirements

- Probe pass-through is bit-exact, and its audio thread does no allocation, locks or I/O (CLAUDE.md hard rules). For an empty plug-in this means `processBlock` leaves the buffer untouched.
- No third-party datasets are committed (CLAUDE.md).
- Code that later features generate from `schemas/` (pydantic, TS types) is not hand-written here; F1 adds no generated code.

### Testing Requirements

- Level 1 coverage baseline from `kb/leap-settings.md`; §3's "Done when" is the real bar.
- Each skeleton has at least one real test, so the test runner is proven to find and run tests: a pytest test in the analyzer, a Node test in the companion, and pluginval on the probe.

### Documentation Requirements

- Short build and test instructions per component (in its README or the root README).
- `THIRD_PARTY.md` as above.

## Success Criteria

- [ ] Every F1 "Done when" criterion in `docs/IMPLEMENTATION.md` §3 is met by running the same checks locally. A green CI run is deferred (Decision 15).
- [ ] The three skeletons sit where `docs/IMPLEMENTATION.md` §2 places them.
- [ ] The CI workflow checks that the compiled `[js]` output is ES5 (ADR-007), and the same check passes locally.
- [ ] The Decisions below hold in the finished skeletons, or any change is recorded here.

## Decisions

The developer left these to the agent's discretion on 2026-12-01, except the license tier, which they chose. The project is for personal use only.

1. **JUCE license tier:** the free personal tier (JUCE 8 "Starter", for individuals and small businesses under its revenue cap). Phase 5 checks the current JUCE 8 EULA wording before recording it. This is §6 open question 14, resolved for v1's personal use; distribution (F12) would reopen it.
2. **Project license:** none. The repo stays all rights reserved for personal use.
3. **How JUCE is pulled in:** CMake `FetchContent`, pinned to the latest JUCE 8.0.x release tag at the time of Phase 3, with the download cached in CI. No submodule, and no extra tool like CPM.
4. **Probe identity:** product name `MC Probe`, manufacturer `Mixing Companion` with code `Mxcp`, plug-in code `Mcpb`, bundle ID `com.mixingcompanion.probe`. These must not change once a Live set uses the probe.
5. **macOS architectures:** universal (arm64 + x86_64), so the probe also loads if Live runs under Rosetta.
6. **pluginval in CI:** a pinned release binary downloaded in CI, run at strictness level 5. That counts as "passes".
7. **`[js]` packaging:** `src/lom/` is bundled into a single ES5 file for `[js]`, and CI checks the output with `es-check es5`. `src/link/` targets the Node version Max 8 bundles; Phase 2 looks it up and records it.
8. **Companion tooling:** npm, with Node's built-in `node:test` runner.
9. **Linux CI runner:** in. It runs the analyzer tests and the TS build. The probe builds only on macOS and Windows.
10. **Lint and type checks in F1:** ruff, pyright, `tsc --strict`, eslint and a clang-format check. clang-tidy waits until the probe has real code (F3).
11. **Catch2:** waits for F3, when the ring buffer gives it something to test. pluginval is F1's probe test.
12. **License recording:** `THIRD_PARTY.md` is hand-written and lists every direct Python, npm and CMake dependency, runtime and dev. A `tools/` script, run in CI, fails when a direct dependency is missing from it. Transitive dependencies aren't listed.
13. **GitHub remote:** `murreyjs/mixing-companion`, public, created with `gh` in Phase 4. The developer chose public on 2026-12-02.
14. **TypeScript version:** pinned to 5.9.x. TypeScript 6.0 deprecates `target: ES5` and 7.0 removes it, and typescript-eslint supports only TypeScript below 6.1. Added 2026-12-02 in Phase 2. The way out, TypeScript for type checks only with Babel or SWC producing ES5, is weighed when ADR-007 is revisited before F7.
15. **CI verification deferred:** the developer took it out of F1 on 2026-12-02. F1 ships `ci.yml` and passes every check locally. Getting CI green, and the deliberate-failure checks, move to a later feature, before F12 at the latest. Recorded as a dated update under F1 in `docs/IMPLEMENTATION.md` §3.

## Open Questions

None.

## Constraints

- Hard rules in `CLAUDE.md`, and the §1 stack: C++20, JUCE 8, CMake; TypeScript (ES5 for `[js]`); Python 3.12+ with uv; GitHub Actions.
- `leap/` is a submodule and isn't edited.

## Assumptions

- GitHub-hosted macOS and Windows runners can build JUCE 8 plug-ins without signing (signing is F12).

## Out of Scope

- Any probe behavior beyond pass-through: ring buffer, sender, protocol (F3).
- Schemas and codegen (F2).
- Signing, notarization and packaging (F12).
- Device `.maxpat`/`.amxd` work and Live API code (F7).
- Getting CI green, and showing each job fails when its check fails (Decision 15).
