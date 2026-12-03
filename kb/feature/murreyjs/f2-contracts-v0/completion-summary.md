# F2 Contracts v0 Completion Summary

**Branch:** `murreyjs/f2-contracts-v0`<br>
**Base Branch:** `main`<br>
**Date:** 2026-12-03<br>
**Author:** Joseph Murrey

---

## Overview

F2 defines the four §4 contracts as versioned JSON Schemas (2020-12): the mix report, the session snapshot, the device protocol and the MCP tools. The probe protocol also gets a byte-level spec for its binary stream. Every later feature exchanges data across one of these contracts, so F2 fixes them before there is any producer or consumer to bend them. Shared fixtures then prove that Python, TypeScript and C++ read them the same way. That serves ADR-005's "shippable later" goal: a native port or a second client needs only the schemas and fixtures, not the Python code.

The spec is F2 in `docs/IMPLEMENTATION.md` §3 and the contract contents in §4. The choices left open are recorded as Decisions 1–10 in [goals.md](goals.md). One decision changed during the work: nlohmann/json was added as a test-only C++ dependency (Decision 3, dated 2026-12-03). As in F1, the new CI job is committed but no CI run has been checked (F1 Decision 15). There are no related GitHub issues.

## What Changed

### High-Level Summary

- Added 40 JSON Schemas under `schemas/`:
  - `snapshot` (2)
  - `device-protocol` (15)
  - `mix-report` (1, plus two documentation examples)
  - `mcp` (14: input and output for each of the seven tools)
  - `probe-protocol` (8 JSON messages)
- Added `schemas/probe-protocol/v0/PROTOCOL.md`, a byte-level spec for the probe's length-prefixed stream and its JSON and audio frames.
- Added shared fixtures: 167 JSON documents and 23 binary frames. Each invalid JSON fixture is paired with the JSON Pointer where it must fail, and each frame with a sidecar giving its expected decode.
- Added `tools/codegen.sh`. It generates pydantic v2 models for the analyzer and type-only TypeScript for the companion, and has a `--check` mode that fails on drift.
- Added frame codecs: `probe/src/Protocol.h` (C++, JUCE-free, no allocation, no exceptions) and `analyzer/src/mixcompanion/contracts/probe_frame.py`. Added `tools/gen_probe_fixtures.py`, which writes the binary fixtures independently of both codecs.
- Added contract tests in each component's own toolchain, plus `tests/contracts/run.sh` as the single run, and a `contracts` CI job.
- Wrote `docs/contracts/README.md` and added dated F2 notes to `docs/IMPLEMENTATION.md` §2 and §4.2.

### Detailed Changes

#### Schemas (`schemas/`)

- Every schema has `$id` `https://mixcompanion.invalid/schemas/<contract>/v0/<name>.schema.json`. Schemas reference each other with relative `$ref`, and validators load everything from disk (Decision 5).
- Top-level documents and messages carry `schema_version` (`^0\.\d+\.\d+$`, starting at `0.1.0`). Objects set `additionalProperties: false` (Decisions 6 and 7). Every property has a `description`.
- `device-protocol`:
  - `device-message` and `service-message` accept any message in their direction.
  - `service-message` allows only `play`, `stop`, `set-loop`, `request-snapshot` and `status`, enforcing the CLAUDE.md rule that the product never writes to the Live set.
  - `snapshot-patch` carries an RFC 6902 `json-patch`.
- `mix-report` references the snapshot's `track-ref`. The MCP outputs that return a report or snapshot reference those schemas instead of copying them (REQ-5).
- `probe-protocol`:
  - `handshake`, `heartbeat` and `pong` come from the probe, and `probe-message` accepts any of them.
  - `arm`, `disarm` and `ping` come from the analyzer, and `analyzer-message` accepts any of them.
  - The feature frame type is reserved for F11 and has no schema.

#### Fixtures (`schemas/fixtures/`)

- The layout is `{valid,invalid}/<contract>/v0/<schema-name>/`. The folder name says which schema a fixture is checked against (Decision 4). This replaces `schemas/probe-protocol/v0/fixtures/` from §2 and §4.2.
- Every schema has at least a minimal and a full valid fixture. Each invalid fixture breaks one rule, and its folder's `cases.json` names the JSON Pointer and the reason.
- The binary frames are in `probe-protocol/v0/frame/`, and each `.bin` has a `.expected.json` sidecar:
  - In a valid sidecar, floats are written as hex bit patterns, so NaN payloads, signed zeros and denormals compare exactly.
  - An invalid sidecar gives the decode error code.

#### Analyzer (`analyzer/`)

- pydantic is now a runtime dependency, and the analyzer's first one. `jsonschema[format-nongpl]` and `datamodel-code-generator` are dev dependencies.
- `contracts/generated/` holds the generated models. It's excluded from coverage and ruff, and it isn't hand-edited.
- `contracts/probe_frame.py` is the Python frame codec. It encodes frames, decodes frames and whole streams, and raises `FrameError` with the PROTOCOL.md error codes.
- `tests/contracts/test_json_fixtures.py`:
  - Every valid fixture validates and every invalid one is rejected at its pointer.
  - Every valid fixture round-trips through its generated model.
  - Every schema's `$id` matches its path.
- `tests/contracts/test_probe_frames.py`: every frame fixture decodes to its sidecar and re-encodes to the same bytes, and every invalid frame raises its sidecar error.

#### Companion (`companion/`)

- `src/contracts/generated/` holds type-only `.d.ts` files, re-exported from `src/contracts/index.d.ts`. Both the `[js]` (ES5) and `[node.script]` tsconfigs include them, and they add nothing to the bundle. They're excluded from eslint.
- Ajv (its 2020-12 build) and `ajv-formats` are dev dependencies. `test/contracts/json-fixtures.test.ts` runs the same valid, invalid and pointer checks as Python. `test/contracts/generated-types.test.ts` fails at the `tsc` step if codegen drops or renames a field.

#### Probe (`probe/`)

- `src/Protocol.h`: a header-only C++ frame codec. It has no JUCE dependency, doesn't allocate and doesn't throw, so F3 can use it on the sender thread.
- `CMakeLists.txt`:
  - A new `PROBE_BUILD_PLUGIN` option. `OFF` builds only the contract tests and skips the JUCE download.
  - Catch2 v3.16.1 and nlohmann/json v3.12.0 are fetched, pinned by hash and used only by the tests.
  - The new `ProbeContractTests` target builds with warnings as errors.
- `tests/contracts/ProbeFrameTest.cpp` has four Catch2 test cases: valid fixtures decode to their sidecars and re-encode bit for bit, invalid fixtures report their errors, the encoder refuses frames the decoder would reject, and error codes match the spec's names.

#### Tools, CI and docs

- `tools/codegen.sh`: stages only the schema files, then runs `datamodel-codegen` and `json2ts`. `json2ts` runs with `--cwd` set to each schema's folder, so `$ref`s resolve on disk and nothing is fetched. With `--check`, it diffs the fresh output against the committed code.
- `tools/gen_probe_fixtures.py`: standard library only. It packs bytes itself and has a `--check` mode. Its four tests are in `tools/tests/`.
- `tests/contracts/run.sh` runs five steps: the codegen drift check, the frame fixture drift check, the Python, TypeScript and C++ contract tests. It reports every failed step and exits 1 if any failed. Set `CONTRACTS_BUILD_DIR` to move the C++ build and `FETCHCONTENT_BASE_DIR` to reuse a download cache.
- `.github/workflows/ci.yml`: a new `contracts` job on Ubuntu. It sets up uv and Node, caches the CMake downloads, and runs `run.sh`.

### New Files

- `schemas/{snapshot,device-protocol,mix-report,mcp,probe-protocol}/v0/*.schema.json` - the 40 contract schemas
- `schemas/mix-report/v0/examples/report.json`, `remeasure.json` - documentation examples, checked as valid fixtures
- `schemas/probe-protocol/v0/PROTOCOL.md` - stream framing, frame layout, decode errors, versioning
- `schemas/fixtures/{valid,invalid}/**` - 167 JSON fixtures, `cases.json` manifests, 23 `.bin` frames with sidecars
- `analyzer/src/mixcompanion/contracts/__init__.py`, `probe_frame.py` - contracts package and Python frame codec
- `analyzer/src/mixcompanion/contracts/generated/**` - generated pydantic models
- `analyzer/tests/contracts/test_json_fixtures.py`, `test_probe_frames.py` - Python contract tests
- `companion/src/contracts/index.d.ts`, `companion/src/contracts/generated/**` - generated TS types and their index
- `companion/test/contracts/json-fixtures.test.ts`, `generated-types.test.ts` - TS contract tests
- `probe/src/Protocol.h` - C++ frame codec
- `probe/tests/contracts/ProbeFrameTest.cpp` - C++ contract tests
- `tools/codegen.sh`, `tools/gen_probe_fixtures.py`, `tools/tests/test_gen_probe_fixtures.py` - codegen, fixture generator and its tests
- `tests/contracts/run.sh` - the one contracts run
- `kb/feature/murreyjs/f2-contracts-v0/{goals,plan,completion-summary}.md` - LEAP workflow files

### Modified Files

- `analyzer/pyproject.toml`, `analyzer/uv.lock` - pydantic, jsonschema, datamodel-code-generator; coverage and ruff exclude generated code
- `companion/package.json`, `package-lock.json` - Ajv, ajv-formats, json-schema-to-typescript
- `companion/tsconfig.lom.json`, `tsconfig.link.json` - include `src/contracts`
- `companion/eslint.config.mjs` - ignore generated types
- `probe/CMakeLists.txt` - `PROBE_BUILD_PLUGIN`, Catch2, nlohmann/json, contract test target
- `THIRD_PARTY.md` - rows for the eight new dependencies
- `.github/workflows/ci.yml` - `contracts` job
- `docs/contracts/README.md` - from a stub to the full contracts guide
- `docs/IMPLEMENTATION.md` - dated F2 notes in §2 and §4.2 on the fixture location
- `README.md`, `probe/README.md`, `schemas/fixtures/README.md` - contracts run, CI row, contract test build

### Deleted Files

- `schemas/{snapshot,device-protocol,mcp}/v0/.gitkeep`, `schemas/mix-report/v0/examples/.gitkeep`, `tests/contracts/.gitkeep` - folders now have content
- `schemas/probe-protocol/v0/fixtures/.gitkeep` - the folder was dropped; frame fixtures live under `schemas/fixtures/` (Decision 4)

## Key Implementation Details

### Tests validate against schemas, not generated code

`jsonschema` (Python) and Ajv (TypeScript) decide whether a fixture is valid or invalid. Generated pydantic models and TS types are only checked for drift, plus a round trip and a compile check. A codegen tool that can't express a rule can't weaken what the contract tests enforce (Decisions 1 and 2).

### Invalid fixtures name where they fail

Each invalid case names a JSON Pointer, and both validators must report an error there. A fixture written to break one rule can't pass by breaking another by accident. Under union schemas, the pointer check accepts nested locations (plan.md, "Error locations differ between validators").

### Fixtures generated independently of the codecs

`gen_probe_fixtures.py` packs bytes with `struct`, separately from `probe_frame.py` and `Protocol.h`, so a shared bug in a codec can't make its own fixtures pass. Python and C++ each decode against the same sidecars, which makes them agree with each other without one depending on the other.

### nlohmann/json for C++ sidecars (Decision 3 update)

Decision 3 didn't name a JSON parser for the C++ tests. nlohmann/json was added as a test-only dependency so the Catch2 tests read the sidecars directly. The alternative, a C++ dump tool whose output Python compares, would have split the C++ check across two languages.

### Architecture Changes

- `schemas/` is now the single definition of every contract, and generated code is enforced by a drift check (CLAUDE.md hard rule).
- `service-message` makes the play, stop and set-loop limit a schema rule, not just a convention in device code.
- The probe build can now run without JUCE (`PROBE_BUILD_PLUGIN=OFF`), so frame tests run fast on any OS.

## Testing

### Test Coverage

- **Analyzer line coverage:** 98% (98 of 100 statements; floor 50%, Level 1). The two missed lines are guard branches in `probe_frame.py`: the zero-channel case in `frame_count` (line 74) and the over-length check in `_wrap` (line 177).
- **Analyzer branch coverage:** 95% (40 of 42 branches, from the same two guards). Generated models are excluded (goals.md Testing Requirements).
- **Companion and probe:** coverage isn't measured. The contract tests exercise every fixture, and both codec round trips cover the whole frame format.

### Test Strategy

- **Contract tests (§5 "Contracts"):** every valid fixture is accepted and every invalid one rejected at its pointer, in Python and TypeScript.
- **Round trips:** pydantic parse then dump gives back the fixture. Frame decode then encode gives back the bytes, in Python and C++.
- **Cross-language agreement:** Python and C++ decode each binary fixture to the same sidecar values.
- **Drift checks:** `codegen.sh --check` and `gen_probe_fixtures.py --check` fail if committed code or fixtures differ from a fresh generation.
- **Static checks:** ruff, pyright (strict), `tsc` on three configs, eslint, `es-check es5`, and clang-format on `Protocol.h` and the tests. The C++ contract target builds with warnings as errors.
- **Negative checks of `run.sh` (Phase 5, each reverted):**
  - Removing `correlation_id` from a valid `play` fixture failed Python and TypeScript.
  - Corrupting one byte of a valid frame failed the drift check, Python and C++.
  - In both cases the script exited 1.

### Test Results

Fresh run on 2026-12-03, macOS (Intel):

| Suite | Tests | Passing | New in F2 |
| --- | --- | --- | --- |
| Analyzer pytest | 374 | 374 | 373 |
| Companion `node:test` | 213 | 213 | 212 |
| Probe C++ contract tests (Catch2) | 4 test cases, 92 assertions | 4 | 4 |
| Probe pass-through test | 1 | 1 | 0 |
| Tools pytest | 14 | 14 | 4 |
| **Total** | **606** | **606** | **593** |

Most Python and TS tests are parameterized, one per fixture. `tests/contracts/run.sh` passes from a clean `build/contracts` (about 2 minutes, including the Catch2 and nlohmann/json downloads). The plug-in build, ctest 2/2 and pluginval strictness 5 (VST3) passed at Phase 4. Phase 5 changed no probe source or CMake file. `check_third_party.py` and clang-format pass.

## Documentation

### Structured API Documentation

- `probe/src/Protocol.h`: header comment on its constraints (no JUCE, no allocation, no exceptions), and comments on each public function and error code.
- `analyzer/src/mixcompanion/contracts/probe_frame.py`: module and function docstrings, with error codes matching PROTOCOL.md.
- Every schema property has a `description`, which carries into the generated pydantic fields and TS doc comments.

### Implementation Documentation

- `schemas/probe-protocol/v0/PROTOCOL.md`: the byte-level spec for the stream and frames.
- `docs/contracts/README.md`: contract index, `$id` and `$ref`, versioning, fixture layout, codegen and the contracts run.

### Source Comments

- `tools/codegen.sh` and `tools/gen_probe_fixtures.py` explain their outputs and `--check` modes. `run.sh` lists its steps and requirements.
- The test modules' docstrings describe the fixture layout they read.

### Usage Documentation

- `README.md`: `contracts` CI row and how to run `run.sh`.
- `probe/README.md`: contract tests and `PROBE_BUILD_PLUGIN=OFF`.
- `schemas/fixtures/README.md`: links to the contracts guide.

## Permanent Documentation Assessment

### Assessment Questions

- **Learned something valuable:** the codegen tools handled cross-file relative `$ref` once `json2ts` ran with `--cwd` set to each schema's folder, and the `.invalid` domain keeps every tool from fetching. Both are recorded in `tools/codegen.sh` and `docs/contracts/README.md`. `kb/` holds only workflow files here (`kb/leap-settings.md`), so there's no `kb/meta/lessons-*`.
- **Architectural decision:** the fixture location changed from §2 and §4.2. It's recorded as dated updates in `docs/IMPLEMENTATION.md`, where ADR-level decisions live in this project.
- **Best practice:** none new.
- **Technical debt:**
  - The `contracts` CI job hasn't been checked green (F1 Decision 15).
  - `additionalProperties: false` must be revisited before F12 (Decision 7).
  - `docs/IMPLEMENTATION.md` and `docs/ADR.md` carry `check-md` violations from before F2.
  - The root README "Status" section still says F1 is next.
- **Implementation docs beyond this feature:** `docs/contracts/README.md` and `PROTOCOL.md` are permanent locations already.

### Documentation Preserved

- `docs/contracts/README.md` and `schemas/probe-protocol/v0/PROTOCOL.md` (permanent locations)
- `docs/IMPLEMENTATION.md` §2 and §4.2: dated updates on the fixture location
- `README.md`, `probe/README.md`, `schemas/fixtures/README.md`, `THIRD_PARTY.md`

## Breaking Changes

None. No producer or consumer of these contracts existed before F2.

## Migration Guide

No action required.

### For Developers

1. Run `uv sync` in `analyzer/` and `npm ci` in `companion/` to pick up the new dependencies.
2. After changing a schema, run `tools/codegen.sh` and commit the output. After changing the frame fixtures, edit and run `tools/gen_probe_fixtures.py`. Never edit generated code or `.bin` files by hand.
3. Run `tests/contracts/run.sh` before pushing contract changes.

## Known Limitations

- **CI unverified:** the `contracts` job runs on every push, but no run has been checked (F1 Decision 15).
- **Semantic rules not checked:** unique finding IDs and cited `track_ref`s existing in the snapshot are left to the report builder (F5) and validator (F6) (Decision 9).
- **Strict objects:** with `additionalProperties: false`, an older reader rejects a newer minor version's fields. That's acceptable while all producers and consumers live in this repo (Decision 7).
- **Schemas written before their producers:** v0 will change as F3–F8 build against it. Additive changes bump the minor version.
- **Runtime validation:** the companion validates only in tests. Runtime validation in `src/link/` waits for F7.

## Future Work

- F3: the probe sender and analyzer receiver on `Protocol.h` and `probe_frame.py`, and the transport choice (§6 question 4).
- F11: the feature-frame payload and its feature schema IDs.
- F6: MCP resources, the advice-rules prompt, and possibly runtime `jsonschema` validation of service output.
- `goal_targets` in the report request (§6 question 8).

## Performance Impact

- Probe plug-in: none. `Protocol.h` isn't called from the plug-in yet, and Catch2 and nlohmann/json aren't linked into it.
- Companion `[js]` bundle: unchanged, because the generated types are type-only.
- Analyzer: pydantic is imported only by the contracts package.
- CI: one new Ubuntu job of about 2 minutes uncached. The JUCE-free probe build keeps it short.

## Related Issues

- None. The repo doesn't track F2 in GitHub issues.

## Verification Steps

1. Check out the branch: `git checkout murreyjs/f2-contracts-v0`
2. Install: `(cd analyzer && uv sync)` and `(cd companion && npm ci)`
3. Run the contracts: `tests/contracts/run.sh`
4. Run the full suites: `(cd analyzer && uv run pytest)` and `(cd companion && npm test)`
5. Check the licenses: `uv run --no-project --python 3.12 tools/check_third_party.py`
6. Try a negative check: remove a required field from any file in `schemas/fixtures/valid/`, rerun `run.sh` and see it fail, then `git checkout` the file.
