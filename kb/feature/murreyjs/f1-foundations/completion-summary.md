# F1 Foundations Completion Summary

**Branch:** `murreyjs/f1-foundations`<br>
**Base Branch:** `main`<br>
**Date:** 2026-12-02<br>
**Author:** Joseph Murrey

---

## Overview

F1 gives the monorepo working skeletons for its three components: the Python analyzer, the TypeScript companion device and the JUCE probe plug-in. Each has a local build, lint and test path that passes. It also adds a GitHub Actions workflow and a `THIRD_PARTY.md` that names JUCE's license tier and every direct dependency, with a checker that keeps the table complete. There is no product behavior yet. Every later feature (F2 contracts onward) builds on these paths.

The spec is F1 in `docs/IMPLEMENTATION.md` §3, with the choices recorded as Decisions 1–15 in [goals.md](goals.md). One deviation: CI verification was taken out of F1 (Decision 15). The workflow is committed and runs on every push to the public repo [murreyjs/mixing-companion](https://github.com/murreyjs/mixing-companion), and every check it runs passes locally, but no CI run has been checked. A dated update under F1 in `docs/IMPLEMENTATION.md` records this.

## What Changed

### High-Level Summary

- Added the analyzer skeleton: a uv project for the `mixcompanion` package with pytest, coverage, ruff and pyright.
- Added the companion skeleton: two TypeScript builds, one ES5 bundle for Max's `[js]` and one Node 16 build for Node for Max, with an ES5 check, eslint and `node:test`.
- Added the probe skeleton: an empty pass-through JUCE 8 plug-in (VST3 and AU, universal on macOS), a bit-exact pass-through test, pluginval and a clang-format check.
- Added a CI workflow covering all of the above plus the license check.
- Filled in `THIRD_PARTY.md` and added `tools/check_third_party.py`, which fails when a direct dependency is missing.
- Created the public GitHub remote and documented build, test and CI commands per component.

### Detailed Changes

#### Analyzer (`analyzer/`)

- `pyproject.toml`: Python 3.12+, `uv_build` backend, src layout. Dev dependency group only (pytest, pytest-cov, ruff, pyright). Runtime libraries are added by the features that use them.
- pytest runs with a 50% coverage floor. ruff uses rule sets E, W, F, I, B, UP, SIM and RUF. pyright runs in strict mode.
- `__version__` comes from the installed package metadata, so `pyproject.toml` is the only place the version is written.
- The §2 subpackages (capture, session, measures, relations, report, validator, mcp_server) got empty `__init__.py` files in place of `.gitkeep`.

#### Companion (`companion/`)

- `src/lom/` is bundled by rollup into one ES5 IIFE, `dist/lom/companion.js`, for `[js]`. Its tsconfig uses `lib: ["ES5"]` and no Node types, so ES2015+ APIs and Node globals fail the type check.
- `src/link/` compiles with `tsc` to CommonJS, ES2021, for Node 16.6: the Node version in Max 8.5, which Live 11 bundles.
- `npm run check:es5` runs `es-check es5` on the bundle. Tests compile to `build/test/` and run under `node --test`.
- eslint uses typescript-eslint's strict, type-checked rules. `node:test`'s `test()` calls are marked safe for `no-floating-promises`.

#### Probe (`probe/`)

- `CMakeLists.txt`: C++20, macOS 10.13 minimum, universal `arm64;x86_64`. JUCE 8.0.17-security is fetched with `FetchContent` and pinned by SHA256. The plug-in identity follows Decision 4.
- `ProbeAudioProcessor`: stereo in and out only, and `processBlock` leaves the buffer untouched. No editor, no parameters, empty state.
- `ProbeTests` is a plain CTest console app (no Catch2, per Decision 11). It compiles the processor with its own copy of the JUCE modules.

#### Tools and CI

- `tools/fetch-pluginval.sh`: downloads pluginval v1.0.4, checks its hash and prints the binary path (macOS, and Windows under Git Bash).
- `tools/check-format.sh`: clang-format 23.1.5 through `uvx` on tracked C++ files. `--fix` applies formatting.
- `tools/check_third_party.py`: standard library only. Compares the manifests with the `THIRD_PARTY.md` table.
- `.github/workflows/ci.yml` has these jobs:
  - analyzer on Ubuntu, macOS and Windows
  - companion on Ubuntu
  - probe on macOS and Windows, with the JUCE download cached and pluginval at strictness 5. macOS adds the universal-binary check, an AU install, `auval` and AU pluginval.
  - clang-format
  - third-party licenses

  Runs on the same branch cancel older ones.

### New Files

- `.github/workflows/ci.yml` - CI workflow for all components
- `analyzer/.python-version`, `analyzer/pyproject.toml`, `analyzer/uv.lock` - uv project and lockfile
- `analyzer/README.md` - analyzer build and test commands
- `analyzer/src/mixcompanion/__init__.py` - package root with `__version__`
- `analyzer/src/mixcompanion/*/__init__.py` - the seven §2 subpackages (replacing `.gitkeep`)
- `analyzer/tests/unit/test_package.py` - version test
- `companion/package.json`, `companion/package-lock.json`, `companion/.nvmrc` - npm project, Node 22 for tooling
- `companion/tsconfig.base.json`, `tsconfig.lom.json`, `tsconfig.link.json`, `tsconfig.json` - shared strict base, ES5 `[js]` target, Node 16 target, test build
- `companion/rollup.config.mjs`, `companion/eslint.config.mjs` - bundler and linter config
- `companion/src/lom/main.ts`, `version.ts`, `max.d.ts` - `[js]` entry, version constant, Max globals
- `companion/src/link/main.ts` - Node for Max entry
- `companion/test/version.test.ts` - version test
- `companion/README.md` - runtime targets with sources, and build and test commands
- `probe/CMakeLists.txt` - plug-in and test targets
- `probe/src/PluginProcessor.h`, `probe/src/PluginProcessor.cpp` - pass-through processor
- `probe/tests/PassThroughTest.cpp` - bit-exact pass-through test
- `probe/.clang-format` - C++ style
- `probe/README.md` - build, test and validation commands
- `tools/fetch-pluginval.sh`, `tools/check-format.sh`, `tools/check_third_party.py` - CI and local helper scripts
- `tools/tests/test_check_third_party.py`, `tools/ruff.toml` - checker tests and lint config
- `kb/feature/murreyjs/f1-foundations/goals.md`, `plan.md`, `completion-summary.md` - LEAP workflow files

### Modified Files

- `README.md` - CI section, and the real clone URL
- `THIRD_PARTY.md` - JUCE license tier and the full dependency table
- `.gitignore` - `companion/build/` and pytest-cov's `.coverage` data
- `docs/IMPLEMENTATION.md` - dated update under F1 deferring CI verification
- `docs/ADR.md` - dated update under ADR-007 on the TypeScript pin and Node 16.6

### Deleted Files

- `.gitkeep` placeholders in `analyzer/tests/unit/`, `companion/src/{lom,link}/`, `companion/test/` and `probe/{src,tests}/` - replaced by real files

## Key Implementation Details

### TypeScript pinned to 5.9 (Decision 14)

TypeScript 6.0 deprecates `target: ES5` and 7.0 removes it. typescript-eslint also supports only TypeScript below 6.1. ADR-007 needs ES5 for `[js]`, so the companion pins `typescript ~5.9.3`. The alternative is TypeScript for type checks only, with Babel or SWC producing ES5. It belongs in the ADR-007 review before F7.

### Node for Max in Live 11 is Node 16.6

Live 11 bundles Max 8.5, whose Node for Max runs Node 16.6. Max 8.6 moved to Node 20.6, but it ships with Live 12. Node 16 and its OpenSSL 1.1.1 have been out of support since September 2023. The link only talks to localhost, so the practical cost is package compatibility: F8's WebSocket client must run on Node 16. Sources are in `companion/README.md`.

### JUCE 8 pinned by tarball hash (Decision 3)

JUCE is fetched as the `8.0.17-security` release tarball with a SHA256 hash, which also makes CI caching simple. JUCE 9 (9.0.6) is out, but §1 and ADR-003 specify JUCE 8, and moving would need its own license check.

### Bit-exact test compares bits, not values

The pass-through test compares buffers with `memcmp`, and feeds edge cases (±0, denormals, float extremes, ±inf, NaN) alongside fixed-seed random samples at nine block sizes. A `==` comparison would miss −0/+0 and NaN changes. A negative check confirmed it catches a realistic bug: a unity-gain multiply with denormals flushed to zero. The compiler had optimized a plain `* 1.0f` away, so that first attempt proved nothing.

### Architecture Changes

None beyond the skeletons. Layout follows `docs/IMPLEMENTATION.md` §2.

## Testing

### Test Coverage

- **Analyzer line coverage:** 100% (2 of 2 statements; floor 50%, Level 1)
- **Analyzer branch coverage:** 100% (no branches yet)
- **Companion and probe:** coverage isn't measured. Each has one behavior test, and the probe test exercises the whole processor.

### Test Strategy

- Unit tests prove each runner finds and runs a test: the analyzer and companion version tests.
- The probe's bit-exact test compares bits across nine block sizes with edge-case samples.
- Plug-in validation: pluginval at strictness 5 on VST3 and AU (16 test groups each), plus `auval`.
- Static checks: ruff, pyright (strict), `tsc --strict` for three configs, eslint (strict, type-checked), `es-check es5`, clang-format.
- The license checker has 10 tests on generated fixture repos, including one against the real repo.
- Negative checks, each temporary and reverted:
  - an arrow function in the bundle fails `check:es5`
  - `Map` and `process` in `src/lom` fail the type check
  - flushing denormals in `processBlock` fails the bit-exact test
  - removing a `THIRD_PARTY.md` row fails the checker

### Test Results

Fresh run on 2026-12-02, macOS (Intel):

- Total tests: 13 (analyzer 1, companion 1, probe 1, tools 10)
- Passing: 13
- New tests added: 13
- pluginval strictness 5: VST3 SUCCESS, AU SUCCESS. `auval`: AU VALIDATION SUCCEEDED.

## Documentation

### Structured API Documentation

- `ProbeAudioProcessor` (`probe/src/PluginProcessor.h`): class comment on the pass-through contract and audio-thread rules.
- `tools/check_third_party.py`: module docstring on sources, row ownership and usage. Public functions have docstrings.

### Implementation Documentation

- `companion/README.md`: runtime targets, the Node 16.6 finding with sources, and the TypeScript pin.
- `probe/README.md`: identity, JUCE pin and AU validation steps.
- `THIRD_PARTY.md`: JUCE Starter tier terms, with the date checked.

### Source Comments

- Config files say why they're set the way they are: ES5 and Node 16 targets, universal builds, identity that must not change, pinned versions.
- `PassThroughTest.cpp` explains why it compares bits.

### Usage Documentation

- `README.md`: CI job table, and where to find local commands.
- `analyzer/README.md`, `companion/README.md`, `probe/README.md`: build and test commands.

## Permanent Documentation Assessment

### Assessment Questions

- **Learned something valuable:** yes. See the TypeScript ES5 removal, Node 16.6 and compiler-folding items above. The component READMEs keep the first two. `kb/` holds only workflow files in this project (`kb/leap-settings.md`), so there's no `kb/meta/lessons-*`.
- **Architectural decision:** the TypeScript pin constrains ADR-007. ADRs live in `docs/ADR.md` here, so ADR-007 got a dated note for the F7 review.
- **Best practice:** none new.
- **Technical debt:** CI unverified (Decision 15). An `analyzer/.coverage` file committed by mistake in Phase 1 was untracked and ignored in `7bd83e4`.
- **Implementation docs beyond this feature:** already in component READMEs, which are permanent.

### Documentation Preserved

- `companion/README.md`, `probe/README.md`, `analyzer/README.md`, `README.md` and `THIRD_PARTY.md` (permanent locations)
- `docs/IMPLEMENTATION.md` §3: dated update on the CI deferral
- `docs/ADR.md` ADR-007: dated update on the TypeScript 5.9 pin and Node 16.6, for the F7 review

## Breaking Changes

None. First code in the repo.

## Migration Guide

No action required.

### For Developers

1. After cloning, run `tools/setup-leap.sh` as before.
2. Install uv, Node 22, CMake 3.22+ and Xcode (macOS) or Visual Studio 2022 (Windows) to build every component.

## Known Limitations

- **CI unverified (Decision 15):** the workflow runs on every push, but no result has been checked. The Windows probe job is the most likely to need fixes. It's due in a later feature, before F12 at the latest.
- **Local pluginval covers x86_64 only:** the development Mac is Intel. The arm64 half is only exercised on Apple Silicon (the macOS CI runner, once verified).
- **Pre-existing markdown violations:** 19 `check-md` errors in `docs/ADR.md` and `docs/IMPLEMENTATION.md` (bold lines used as headings, one list spacing). They predate F1. Every file F1 added or edited passes, apart from those existing lines.
- **The installed AU doesn't update on rebuild:** `MC Probe.component` in `~/Library/Audio/Plug-Ins/Components` must be copied again after each build.

## Future Work

- Get CI green and run the deliberate-failure checks (Decision 15).
- ADR-007 review before F7: the TypeScript pin, or Babel/SWC for ES5.
- F8: pick a WebSocket client that runs on Node 16.6.
- Weigh JUCE 9 separately, including its license.
- F3: Catch2 and clang-tidy for the probe (Decisions 10 and 11).

## Performance Impact

- The probe adds no processing: `processBlock` is empty.
- An uncached probe Release build takes about 5 minutes on the development Mac. The JUCE download takes about 80 seconds.

## Related Issues

No GitHub issues are tracked for F1. The repo was created during this feature.

- Implements F1 in `docs/IMPLEMENTATION.md` §3.
- Resolves §6 open question 14 (JUCE license tier) for v1's personal use.

## Verification Steps

1. Check out the branch: `git checkout murreyjs/f1-foundations`
2. Analyzer: `cd analyzer && uv sync && uv run pytest && uv run ruff check && uv run ruff format --check && uv run pyright`
3. Companion: `cd companion && npm ci && npm run typecheck && npm run lint && npm run build && npm run check:es5 && npm test`
4. Probe: `cmake -S probe -B probe/build -DCMAKE_BUILD_TYPE=Release && cmake --build probe/build --config Release && ctest --test-dir probe/build -C Release`
5. Plug-in validation: follow `probe/README.md` (pluginval on VST3; install the AU, then `auval` and pluginval)
6. Format and licenses: `tools/check-format.sh && python3 tools/check_third_party.py && uvx pytest tools/tests`
