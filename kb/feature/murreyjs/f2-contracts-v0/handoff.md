# F2 Contracts v0 Handoff

**Date:** 2026-12-03

---

## Active Branch & Last Commit

- Branch: `murreyjs/f2-contracts-v0`, local only (no upstream; not pushed). Push it before resuming on another machine.
- HEAD before this handoff: `fa43c9e` (Phase 4 checked off).
- The branch also carries `b3e3f0e` (F1 handoff consumed), which never went to `main` on its own.

## Current Status

- **Phases 1–4:** done and reviewed. Every Phase 1–4 box in [plan.md](plan.md) is checked.
  - Phase 1: snapshot contract and codegen pipeline.
  - Phase 2: device protocol.
  - Phase 3: mix report and MCP.
  - Phase 4: probe protocol. Its decision point is resolved: nlohmann/json, test-only (goals.md Decision 3).
- **Phase 5 (one run, CI, docs):** not started.
- Facts Phase 5 needs:
  - **Contract checks that `tests/contracts/run.sh` must run:**
    - `tools/codegen.sh --check`
    - `python3 tools/gen_probe_fixtures.py --check`
    - Analyzer: `uv run pytest tests/contracts` in `analyzer/`. It covers `test_json_fixtures.py` and `test_probe_frames.py`.
    - Companion: `npm test`. The contract tests are `test/contracts/*.test.ts`, compiled by `pretest`.
    - Probe: `cmake -S probe -B build/contracts -DPROBE_BUILD_PLUGIN=OFF`, then `cmake --build build/contracts` and `ctest --test-dir build/contracts`. The `ProbeFrameContract` test needs no JUCE.
  - **Running the analyzer contract tests alone:** the coverage floor (50%, `--cov-fail-under`) applies to every pytest run, so check it doesn't trip.
  - `build/contracts/` already exists locally (Catch2 and nlohmann/json fetched).
  - **CI:** add a `contracts` job to `.github/workflows/ci.yml` (Linux) that runs `run.sh`. It needs uv, Node and CMake. Per F1 Decision 15 it isn't verified green.
  - **Docs to write:**
    - `docs/contracts/README.md`: the contract index, fixture layout, `cases.json` and the `.expected.json` sidecars, examples, the versioning rule, codegen, the generator and `run.sh`.
    - A dated note in `docs/IMPLEMENTATION.md` §2 and §4.2: fixtures moved from `schemas/probe-protocol/v0/fixtures/` to `schemas/fixtures/{valid,invalid}/<contract>/v0/<schema-name>/`.
    - A line in the root README.
    - Probe README: `PROBE_BUILD_PLUGIN` and the contract tests.
  - `docs/ADR.md` and `docs/IMPLEMENTATION.md` already had 19 `check-md` violations before F2. Lint only what changes.
- Conventions:
  - Run `check-md` with `uvx --from ./leap/check-md check-md <files>`.
  - Run clang-format through `tools/check-format.sh` (pinned version). Apply it with `uvx -q --from clang-format==<version> clang-format -i`.
  - `tools/` Python is linted with `uvx ruff check --config tools/ruff.toml tools`.

## Tests State

All pass locally as of `fa43c9e`:

| Check | Result |
| --- | --- |
| Analyzer pytest | 374 passed, coverage 98% (2 guard lines in `probe_frame.py`) |
| ruff, format, pyright strict | clean |
| Companion typecheck, build, `check:es5`, lint, test | pass (213/213) |
| C++ contract tests (`build/contracts`) | 92 assertions in 4 test cases |
| Plug-in build (`probe/build`) | ctest 2/2, pluginval strictness 5 VST3 SUCCESS |
| `codegen.sh --check`, `gen_probe_fixtures.py --check`, tools tests (14), `check_third_party.py`, clang-format | pass |

## Stash/Pending Edits

- None. The working tree is clean apart from this file, and there are no stashes.

## Next Actions

1. Run `/leap-resume`.
2. `/leap-dev Phase 5`. It's mostly a TDD exception (script, CI config and docs), so verify by hand:
   - `tests/contracts/run.sh` passes from a clean `build/contracts`.
   - It fails after hand-breaking a valid fixture. Revert the fixture afterwards.
3. Confirm the Phase 5 boxes and the goals.md Success Criteria with the developer.
4. `/leap-finish`, then `/leap-pr`.
