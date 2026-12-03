# F2 Contracts v0 Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-02

---

## Overview

Phase 1 builds the whole pipeline (schema loading, fixtures, Python and TS validation tests, codegen and its drift check) on a single contract, the snapshot. It goes first because the other contracts reference its `track_ref`. Phases 2 and 3 add the JSON contracts that build on it: the device protocol, then the mix report and MCP tools. Phase 4 adds the probe protocol, the one binary contract and the only one C++ reads. Phase 5 adds the single `tests/contracts` run, the CI job and the docs. The spec is F2 in `docs/IMPLEMENTATION.md` §3 and §4; the choices are the Decisions in [goals.md](goals.md).

**Development Approach:** TDD. For a schema, the fixtures are the tests: each phase writes its valid and invalid fixtures (with their expected error locations) before the schema, sees the tests fail, then writes the schema. Codecs (Python and C++ frame encode and decode) are test-first in the usual way.

### Overall Assessment

- **Complexity:** MEDIUM. Phase 1 carries most of the tooling work. Later phases mostly add schemas and fixtures to a harness that already works.
- **Risk:** MEDIUM. Codegen tools' handling of 2020-12 and cross-file `$ref` is the main unknown, and Phase 1 tests it before the other schemas exist.

## Phase 1: Pipeline on the snapshot contract

### Goals

- `schemas/snapshot/v0/snapshot.schema.json` covers the §4.3 snapshot shape, with `track_ref` as its own schema (`track-ref.schema.json`) for the other contracts to reference.
- Fixture layout, error-location manifests, Python and TS validation tests, codegen and its drift check all work on this one contract.

### Approach

- **Fixtures** (goals.md Decision 4): `schemas/fixtures/{valid,invalid}/snapshot/v0/<schema-name>/<case>.json`. Each invalid folder has a `cases.json` mapping each file to `{ "pointer": "<JSON Pointer>", "reason": "<text>" }`. The pointer is where a validator reports the error, so for a missing or extra property it's the object that holds it. A test fails if a fixture has no manifest entry or an entry has no file.
- **Valid cases:** a minimal set (master track only), a full set (audio, MIDI, group, return and master tracks, sends, a built-in device and a plug-in device, quantized and continuous parameters).
- **Invalid cases:** a missing required field, a wrong type, an unknown `kind`, an extra property, `schema_version` with major 1, a `track_ref` without its LOM id.
- **Schema IDs** (Decision 5): `$id` under `https://mixcompanion.invalid/schemas/`, relative `$ref` between files.
- **Python tests** in `analyzer/tests/contracts/`: a helper loads every `*.schema.json` under `schemas/` into a `referencing` registry, so nothing is fetched. Each valid fixture validates with `jsonschema` (Draft 2020-12, format checking on) and parses into its generated pydantic model. Dumping the model (`mode="json"`, `exclude_unset=True`) gives back the fixture unchanged. Each invalid fixture is rejected, and an error (searching nested `context` errors too) is reported at its manifest pointer.
- **TS tests** in `companion/test/contracts/`: the same checks with Ajv's 2020-12 build plus `ajv-formats`, every schema registered by `$id`. Ajv reports error locations as `instancePath`.
- **Codegen:** `tools/codegen.sh` runs `datamodel-codegen` (from the analyzer's dev environment) into `analyzer/src/mixcompanion/contracts/generated/`, and `json2ts` (from the companion's dev dependencies) into `companion/src/contracts/generated/`. Both get a "generated, do not edit" header. `tools/codegen.sh --check` generates into a temp folder and diffs against the committed files.
- **Generated code in the toolchains:** ruff and eslint skip the generated folders. pyright checks them in basic mode instead of strict. Coverage omits them. `companion/src/contracts/index.ts` re-exports the types, and the `[js]` and link tsconfigs both include `src/contracts`. The link config's `rootDir` widens from `src/link` to `src`, and its output paths change to match.
- **Dependencies:** pydantic (analyzer runtime). jsonschema and datamodel-code-generator (analyzer dev). ajv, ajv-formats and json-schema-to-typescript (companion dev). Each gets a `THIRD_PARTY.md` row in this phase.

### Testing

- Python and TS contract tests as above, written and failing before the schema exists.
- `tools/codegen.sh --check` passes, and fails after a deliberate edit to a generated file (checked once by hand).
- Existing checks still pass: analyzer pytest, ruff and pyright; companion build, test, lint and `check:es5`; `tools/check_third_party.py`.

### Success Criteria

- [x] Snapshot and `track_ref` schemas written, with valid and invalid fixtures.
- [x] Python and TS contract tests pass, including the pointer check and the pydantic round trip.
- [x] Codegen writes pydantic and TS types, and the drift check passes.
- [x] Generated TS compiles under the ES5 `[js]` target and `check:es5` passes.
- [x] `THIRD_PARTY.md` has rows for the new dependencies, and the checker passes.

### Explicitly Deferred

- The single `tests/contracts/run.sh` and the CI job (Phase 5).
- Snapshot semantics the schema can't check, such as group parents existing (goals.md Decision 9).

**Rationale:** proving the tooling on one contract keeps a codegen or validator problem from multiplying across four contracts.

**Risk:** MEDIUM. See "Codegen and cross-file `$ref`" under Risk Mitigation.

---

## Phase 2: Device protocol

### Goals

- One schema per §4.3 message in `schemas/device-protocol/v0/`, and two direction unions: `device-message.schema.json` (device → service) and `service-message.schema.json` (service → device, the device's command allowlist). *Changed 2026-12-02 from a single `message.schema.json`, so the device validates incoming traffic against the five commands only.*

### Approach

- Shared envelope fields: `type` (a `const` per message), `schema_version`, and `correlation_id` (a UUID string) on requests and on the `ack` or `error` that answers them.
- Device → service: `hello`, `snapshot` (references the snapshot schema), `snapshot_patch` (an RFC 6902 operation list, schema written here), `transport_state`, `probe_map`, `ack`, `error`.
- Service → device: `request_snapshot`, `set_loop`, `play`, `stop`, `status`. Nothing else validates, which keeps the CLAUDE.md hard rule.
- Each union is a `oneOf` over its direction's message schemas. It also sets Ajv's `discriminator` on `type` so Ajv's errors stay readable; `jsonschema` ignores that keyword.
- Invalid fixtures for `service-message` include an unknown command such as `set_parameter`, which must be rejected.

### Dependencies

- Phase 1's harness and `track_ref`.

### Testing

- Valid and invalid fixtures for every message, with error locations checked in Python and TS.
- Union-schema fixtures: each message type accepted; an unknown `type` and a write-style command rejected.

### Success Criteria

- [x] All twelve message schemas, `json-patch` and the two direction unions written, with fixtures.
- [x] Python and TS contract tests pass; codegen drift check passes.

### Explicitly Deferred

- Checking that a patch actually applies to a snapshot (F7).

---

## Phase 3: Mix report and MCP tools

### Goals

- `schemas/mix-report/v0/mix-report.schema.json` covers §4.1.
- `schemas/mcp/v0/` has `<tool>-input.schema.json` and `<tool>-output.schema.json` for all seven §4.4 tools (tool names in kebab case). *Changed 2026-12-03 from `<tool>.input`: a dot breaks the generated Python module path.*

### Approach

- **Mix report:** `meta` (with `measure_versions` entries carrying `status: placeholder | validated`, and `snapshot_hash` matching `^sha256:[0-9a-f]{64}$`), `tracks[]` (master is `kind: master`), `findings[]` (`id` matching `^f[0-9]+$`, `type` as the §4.1 enum, `severity` 0–1), and optional `deltas`. Track references use the snapshot's `track_ref`.
- **The report size budget (§4.1):** `findings` gets a `maxItems` cap (starting at 50, a placeholder value), so the cap is part of the contract.
- **Documentation examples:** `schemas/mix-report/v0/examples/` gets one plain report and one re-measure report with deltas. Both are checked as valid fixtures.
- **MCP:** the outputs of `listen`, `remeasure`, `get_report` and `analyze_files` reference the mix report schema, and `snapshot`'s output references the snapshot schema. The `validate_suggestions` input and output are written in full here.

### Dependencies

- Phase 1 (snapshot, `track_ref`).

### Testing

- Valid fixtures: a minimal report, a full report, a re-measure report with deltas, and minimal and full fixtures per MCP tool input and output.
- Invalid fixtures, including:
  - a finding with severity above 1
  - an unknown finding `type`
  - an unknown measure `status`
  - a bad `snapshot_hash`
  - too many findings
  - a `validate_suggestions` suggestion without `finding_ids`

### Success Criteria

- [x] Mix report and fourteen MCP schemas written, with fixtures and the two examples.
- [x] Python and TS contract tests pass; codegen drift check passes.

### Explicitly Deferred

- MCP resources and the advice-rules prompt (F6, F10).
- `goal_targets` (§6 question 8).

---

## Phase 4: Probe protocol

### Goals

- `schemas/probe-protocol/v0/PROTOCOL.md` specifies the stream and the binary frame layout.
- JSON schemas exist for the probe's JSON messages.
- Python and C++ encode and decode the binary frames, and agree on every fixture.

### Approach

- **Draft layout** (goals.md Decision 8; PROTOCOL.md is final). All fields little-endian. `u32` length (bytes after the prefix), then a common header: magic `MCPF`, `u16` version (1), `u8` frame type (1 JSON, 2 audio, 3 feature reserved), `u8` flags (all reserved, must be 0).
- **Audio frame:** `u64` sequence, `i64` `time_in_samples`, `f64` `ppq_position`, `f64` tempo, `u32` frame count, `u16` channel count, `u8` `is_playing`, `u8` reserved, then interleaved `f32` samples. The header is padded so the samples start on an 8-byte boundary. Sample rate comes from the handshake, not each frame.
- **JSON frame:** a UTF-8 JSON payload, checked against the probe-protocol message schemas: `handshake`, `arm`, `disarm`, `ping`, `pong`, `heartbeat` (with drop counter).
- **Decode error codes**, named in PROTOCOL.md: `truncated`, `bad_magic`, `unsupported_version`, `unknown_frame_type`, `reserved_bits_set`, `bad_length`, `bad_channel_count`.
- **Fixture generator:** `tools/gen_probe_fixtures.py` writes `.bin` fixtures and `.expected.json` sidecars into `schemas/fixtures/{valid,invalid}/probe-protocol/v0/frame/`.
  - Valid sidecars list the decoded header fields and each sample as its 8-hex-digit float32 bit pattern, so `-0.0`, denormals and NaN payloads compare exactly.
  - Invalid sidecars give the expected error code.
  - Valid cases:
    - stereo while playing
    - mono
    - transport stopped
    - a stream of several frames, with a JSON frame between audio frames
    - special float values
  - Invalid cases: one per error code.
- **Python codec** in `mixcompanion/contracts/probe_frame.py`, using `struct`.
- **C++:** `probe/src/Protocol.h` is header-only, has no JUCE dependency, and doesn't allocate or throw. It decodes into a view over the caller's buffer, and encodes into a caller-supplied buffer. Errors come back as an enum.
- **C++ tests:** a `ProbeContractTests` Catch2 target reads the fixtures and sidecars. It parses the sidecars with nlohmann/json (test-only, see Decision Points).
- **Build without JUCE:** a `PROBE_BUILD_PLUGIN` CMake option (default ON) skips JUCE and the plug-in when it's OFF. That lets the contract tests build quickly and on Linux. Catch2 and nlohmann/json are pulled with `FetchContent`, pinned by hash.

### Dependencies

- Phase 1's harness for the JSON message schemas.

### Testing

- Python and C++: every valid fixture decodes to its sidecar's values, and encoding the decode gives back the input bytes. Every invalid fixture gives its sidecar's error code.
- Python: the generator reproduces the committed fixtures byte for byte. Property tests aren't added; hypothesis isn't a dependency yet.
- JSON message fixtures go through the Phase 1 harness in Python and TS.
- The existing probe build and `PassThroughIsBitExact` test still pass with `PROBE_BUILD_PLUGIN=ON`.

### Success Criteria

- [x] PROTOCOL.md, the JSON message schemas, the generator and the fixtures written.
- [x] Python and C++ frame tests pass, round trips included.
- [x] Probe still builds and passes its existing tests; clang-format check passes.
- [x] `THIRD_PARTY.md` rows for Catch2 and nlohmann/json; checker passes.

*Changes, 2026-12-03:* the audio header isn't padded. Counted from after the length prefix, samples already start at an 8-byte boundary (offset 48), and both codecs copy samples out instead of casting the buffer. The C++ contract test program targets macOS 10.15 for `std::filesystem`; the plug-in stays at 10.13.

### Explicitly Deferred

- The socket transport, the ring buffer and the sender (F3, §6 question 4).
- The feature frame payload (F11).

**Complexity:** MEDIUM. The binary format needs matching codecs in two languages, plus the generator.

---

## Phase 5: One run, CI and docs

### Goals

- `tests/contracts/run.sh` is the single F2 "Done when" run.
- CI runs it, and the docs explain the contracts.

### Approach

- `tests/contracts/run.sh` runs these steps and fails if any fails:
  - the codegen drift check
  - the analyzer contract tests (`uv run pytest tests/contracts` in `analyzer/`)
  - the companion contract tests
  - the probe contract tests (configure with `PROBE_BUILD_PLUGIN=OFF` into `build/contracts`, build, then `ctest`)
- A `contracts` job in `.github/workflows/ci.yml` runs the script on Linux. Per F1 Decision 15, F2 doesn't verify it green.
- Docs:
  - `docs/contracts/README.md`: index, fixture layout, manifest and sidecar format, the versioning rule, and how to run codegen and the tests.
  - A dated update in `docs/IMPLEMENTATION.md` §2 and §4.2 for the fixture location (goals.md Decision 4).
  - Root README: a line on the contracts run.
- `check-md` runs on every changed Markdown file.

### Dependencies

- Phases 1–4.

### Testing

- `tests/contracts/run.sh` passes from a clean `build/contracts`.
- It fails when a valid fixture is broken by hand (checked once, then reverted).
- The full local check list from F1 still passes.

### Success Criteria

- [ ] `tests/contracts/run.sh` passes and covers Python, TypeScript and C++.
- [ ] CI job added (verification deferred, F1 Decision 15).
- [ ] Docs written, and `check-md` passes on them.
- [ ] Every goals.md Success Criterion holds when checked locally.

### Explicitly Deferred

- A green CI run (F1 Decision 15).

---

## Risk Mitigation

### Codegen and cross-file `$ref`

`datamodel-codegen` and `json2ts` may handle cross-file `$ref`, `const` or `oneOf` badly. The `$ref` parser behind `json2ts` may also try to fetch `$id` URLs.

#### Mitigation

Phase 1 tests a cross-file `$ref` (snapshot to `track_ref`) before more schemas exist. If a tool tries to fetch, a custom resolver maps the `.invalid` base to `schemas/`. If a tool can't handle a construct, the schemas stay inside the subset both tools handle, and the change is recorded in goals.md. Contract tests validate against the schemas, never against the generated code, so a codegen limit can't weaken what the tests check.

### Error locations differ between validators

`jsonschema` and Ajv can report different paths for the same broken fixture, especially under `oneOf`.

#### Mitigation

The pointer check passes if the expected pointer is among the reported locations, nested ones included. Union-schema invalid cases are limited to root-level failures, and each message's detailed cases are tested against that message's own schema.

### Pydantic round trip not exact

Defaults, aliases or float formatting may make the dump differ from the fixture.

#### Mitigation

Use `exclude_unset=True` and keep schema defaults out of v0. Where a difference can't be avoided, record it in the test as a stated exception, not a silent normalization.

## Decision Points

### After Phase 1

- Continue if both codegen tools handle the snapshot's cross-file reference and the pointer check works in both languages.
- Otherwise, reassess the codegen tools (goals.md Decisions 1 and 2) or inline `track_ref`, and record the change in goals.md.

### Before Phase 4

- nlohmann/json is a new test-only dependency that goals.md Decision 3 doesn't name. It is the simplest way for C++ tests to read the JSON sidecars. The alternative, a C++ dump tool whose output Python compares, avoids the dependency but splits the C++ check across two languages. Record whichever is used in goals.md Decision 3. *Resolved 2026-12-03: nlohmann/json, test-only (goals.md Decision 3).*

## Notes

- Fixture counts above are minimums. Add cases while writing schemas when a rule has no fixture that breaks it.
