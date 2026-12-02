# F1 Foundations Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-01

---

## Overview

One phase per F1 deliverable. Phases 1–3 build each skeleton and its local build and test path. Phase 4 puts all three into CI on a new GitHub remote. Phase 5 records licenses and adds the check that keeps `THIRD_PARTY.md` complete. The spec is F1 in `docs/IMPLEMENTATION.md` §3; the choices are the Decisions in [goals.md](goals.md).

**Development Approach:** TDD where there's behavior to test. In a skeleton that's mostly "the runner finds and runs a test" and "pass-through is bit-exact", so each phase writes its first test before the code that makes it pass.

### Overall Assessment

- **Complexity:** MEDIUM. Three toolchains (uv, npm/tsc, CMake/JUCE) and three CI OSes, though each piece is small.
- **Risk:** MEDIUM. The probe build on Windows and the universal macOS build, AU validation in CI, and the ES5 bundling for `[js]` are the parts most likely to need iteration. Everything else is routine.

## Phase 1: Analyzer skeleton

### Goals

- `analyzer/` is a uv project for the `mixcompanion` package, and `uv run pytest` passes.
- ruff and pyright run clean.

### Approach

- `analyzer/pyproject.toml`: Python `>=3.12`, src layout at `src/mixcompanion/` (the existing subpackage folders from §2 get `__init__.py`), build backend from uv's default.
- Dev dependencies only for now: pytest, pytest-cov, ruff, pyright. Runtime libraries from §1 (numpy, scipy, librosa, …) are added by the features that use them, so `THIRD_PARTY.md` only lists what's really used.
- Commit `uv.lock` and a `.python-version`.
- Coverage threshold set to Level 1's 50% in pytest config.

### Testing

- First test (written before the package exists): `mixcompanion` imports and exposes a `__version__` that matches `pyproject.toml`.
- `uv run pytest`, `uv run ruff check`, `uv run ruff format --check` and `uv run pyright` all pass locally.

### Success Criteria

- [x] `cd analyzer && uv run pytest` passes with coverage ≥ 50%.
- [x] ruff (lint and format) and pyright pass.
- [x] Analyzer build and test commands documented.

### Explicitly Deferred

- Runtime dependencies, the CLI and the MCP server (F4–F6).
- Generated pydantic models (F2).

---

## Phase 2: Companion skeleton

### Goals

- `companion/` builds with `npm run build`: `src/lom/` into one ES5 file for `[js]`, `src/link/` for Node for Max.
- `npm test` runs a `node:test` suite, and the ES5 check passes.

### Approach

- `companion/package.json` (npm), with dev dependencies: typescript, a bundler for the `[js]` output (rollup with its TypeScript plugin, or tsc `outFile` if that's enough for one file), es-check, eslint with typescript-eslint.
- Two tsconfigs sharing a strict base: `tsconfig.lom.json` (`target: ES5`, `lib: ["ES5"]`, no DOM) and `tsconfig.link.json` (target matching Max 8's Node).
- Look up the Node version Max 8's Node for Max bundles and record it in `companion/README.md` with its source (ADR-007).
- One trivial module in each of `src/lom/` and `src/link/`, so both builds have something to compile. No Live API or networking code.
- `npm run check:es5` runs `es-check es5` on the `[js]` output.

### Dependencies

- None on Phase 1.

### Testing

- First test: a pure function in `src/lom/` tested under Node from `test/`. The test runs against the TS source (or the compiled output), not inside Max.
- A negative check: temporarily add an ES2015+ construct to the `[js]` output and confirm `check:es5` fails, then remove it.

### Success Criteria

- [x] `npm run build`, `npm test`, `npm run lint` and `npm run check:es5` pass.
- [x] `tsc --strict` is on for both targets.
- [x] The Max 8 Node version is recorded with its source.

### Explicitly Deferred

- `.maxpat`/`.amxd`, `LiveAPI` code and the WebSocket client (F7–F8).
- Generated TS types (F2).

---

## Phase 3: Probe skeleton

### Goals

- An empty pass-through JUCE 8 plug-in that builds as VST3 (and AU on macOS) with CMake.
- A test shows pass-through is bit-exact, and pluginval passes on it locally (macOS).

### Approach

- `probe/CMakeLists.txt`: C++20, JUCE fetched with `FetchContent` at a pinned 8.0.x tag, `juce_add_plugin` with the identity from goals.md Decision 4, formats VST3 and AU (AU on Apple only), `CMAKE_OSX_ARCHITECTURES="arm64;x86_64"`.
- `src/PluginProcessor.{h,cpp}`: stereo in/out, no parameters, `processBlock` leaves the buffer untouched, generic or no editor. No allocation, locks or I/O on the audio thread.
- A small CTest executable (plain `juce_add_console_app` or a test executable linked to the plug-in's shared code, no Catch2) that feeds random buffers through `processBlock` at several block sizes and compares sample by sample.
- `.clang-format` at the repo root (or in `probe/`), with a format check target.
- A pinned pluginval release binary downloaded by a script in `tools/`, which Phase 4 reuses.

### Dependencies

- Xcode and CMake installed locally.

### Testing

- First test: the bit-exact pass-through test, written before `processBlock`.
- pluginval at strictness 5 on the built VST3 and AU (macOS, locally).

### Success Criteria

- [x] `cmake --build` produces VST3 and AU, both universal.
- [x] The bit-exact pass-through test passes under `ctest`.
- [x] pluginval at strictness 5 passes on VST3 and AU locally.
- [x] clang-format check passes.
- [x] Probe build and test commands documented.

### Explicitly Deferred

- Ring buffer, sender, protocol and play-head stamping (F3).
- Catch2 and clang-tidy (F3).
- Signing and notarization (F12).

**Risk:** MEDIUM

First JUCE build in the repo. AU validation, universal builds and `FetchContent` download time are the likely snags.

---

## Phase 4: CI

### Goals

- A GitHub Actions workflow that, on every push and pull request, runs each part of §3's "Done when" and goes green.

### Approach

- Create the public repo `murreyjs/mixing-companion` with `gh` and push (visibility per goals.md Decision 13).
- `.github/workflows/ci.yml`, one job per component:
  - **analyzer** on ubuntu, macOS and Windows: `astral-sh/setup-uv`, ruff, pyright, `uv run pytest`.
  - **companion** on ubuntu: `npm ci`, build, lint, test, `check:es5`.
  - **probe** on macOS (VST3 + AU, universal) and Windows (VST3): configure, build, ctest, pluginval at strictness 5 on each format, clang-format check on one runner. Cache the JUCE `FetchContent` download.
- Concurrency group per branch so superseded runs are cancelled.

### Dependencies

- Phases 1–3.

### Testing

- A green run on the branch.
- One deliberate failure per component (failing test, ES5 violation, plug-in change pluginval rejects) shows the job turns red, then gets reverted. These are temporary pushes, not kept commits.

### Success Criteria

- [ ] CI is green on all jobs and OSes.
- [ ] Each component job is shown to fail when its check fails.
- [ ] Root README notes CI and how to run the same checks locally.

**Status (2026-12-02):** verification paused at the developer's request. The repo is public and pushed, and `ci.yml` (`35373f8`) and the README section (`143d4a2`) are committed, but no run has happened yet: GitHub Actions had a major outage when they were pushed. Still to do, before `/leap-finish`: get a green run on all jobs (fixing what fails), then the deliberate-failure checks.

### Explicitly Deferred

- Release builds, artifacts and signing (F12).
- Branch protection rules (a repo setting; the developer can add them).

**Risk:** MEDIUM

Windows JUCE build and pluginval on hosted runners can differ from local behavior. Expect a few iterations.

---

## Phase 5: THIRD_PARTY.md and license check

### Goals

- `THIRD_PARTY.md` lists JUCE's license tier and every direct Python, npm and CMake dependency with its license.
- CI fails when a direct dependency is missing from it.

### Approach

- Check the current JUCE 8 EULA for the free personal ("Starter") tier and record it, with a link and the date checked.
- One row per direct dependency from `analyzer/pyproject.toml`, `companion/package.json` and the probe's `FetchContent` declarations, plus test tools CI downloads (pluginval, GPL, used only as a test tool). Licenses read from each package's metadata.
- `tools/check-third-party.py` (stdlib only, run with `uv run` or plain Python) parses those three sources and the table, and exits non-zero on any dependency not listed. Added as a CI job.

### Dependencies

- Phases 1–4 (the dependency set is final for F1).

### Testing

- First tests: pytest tests for the checker against small fixture files (a listed dependency passes, an unlisted one fails, a removed one is reported), written before the script.
- The checker passes on the real repo, in CI.

### Success Criteria

- [x] `THIRD_PARTY.md` names JUCE's tier and lists every direct dependency with its license.
- [ ] The checker's tests pass, and it runs in CI and passes.
- [ ] All F1 "Done when" criteria in §3 hold on a green CI run.

**Status (2026-12-02):** the checker's 10 tests pass and it passes on the repo locally. The `third-party` CI job is committed but unverified, waiting with the rest of Phase 4's CI checks.

### Explicitly Deferred

- Transitive dependencies (goals.md Decision 12).
- License re-check for distribution (F12).

---

## Risk Mitigation

### JUCE build problems on Windows or in CI

#### Mitigation

Get the probe green locally on macOS first (Phase 3), then add Windows in CI with caching. Keep the plug-in minimal so failures point at the toolchain, not the code.

### `[js]` ES5 output isn't what Max 8 accepts

#### Mitigation

`es-check` guards syntax in CI. Loading the bundle in Max is a manual check deferred to F7, when device code starts and ADR-007 is revisited.

### Private repo Actions minutes

#### Mitigation

Visibility is chosen in Phase 4 with this in mind. If private, the probe jobs run on push to `main` and pull requests only, and caches keep build times down.

## Decision Points

### After Phase 3

- Continue if the probe builds universal and passes pluginval locally.
- Reassess universal builds or the JUCE fetch method (goals.md Decisions 3 and 5) if they cause persistent trouble, and record any change in goals.md.

### After Phase 4

- Continue if CI is green on all OSes.
- Reassess the CI matrix (e.g. analyzer on ubuntu only) if minutes or run time are a problem.

## Notes

- The bit-exact pass-through test in Phase 3 is a plain CTest executable, not Catch2, which goals.md Decision 11 leaves for F3.
