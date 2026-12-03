# F2 Contracts v0

**Branch:** `murreyjs/f2-contracts-v0`<br>
**Base Branch:** `main`<br>
**Completion Summary:** [`kb/feature/murreyjs/f2-contracts-v0/completion-summary.md`](completion-summary.md)

---

## Summary

F2 defines the four contracts in `docs/IMPLEMENTATION.md` §4 as versioned JSON Schemas (2020-12): mix report, session snapshot, device protocol and MCP tools. A byte-level spec covers the probe's binary stream. Shared fixtures prove that Python, TypeScript and C++ read them the same way, and one command, `tests/contracts/run.sh`, checks all of it. That meets the F2 "Done when" in §3.

## Key Changes

- **Schemas (`schemas/`):** 40 schemas, plus `probe-protocol/v0/PROTOCOL.md` for the frame layout.
  - Every schema has an `$id` on a never-resolving `.invalid` domain, and schemas reference each other with relative `$ref`.
  - Strict objects; `schema_version` `0.1.0`.
  - `service-message` allows only play, stop, set loop, request snapshot and status, so the never-write-to-Live rule is now a schema rule.
- **Fixtures (`schemas/fixtures/{valid,invalid}/<contract>/v0/<schema>/`):** 167 JSON fixtures and 23 binary frames.
  - Each invalid fixture names the JSON Pointer where it must fail.
  - Each frame has an `.expected.json` sidecar with its expected decode.
  - This location replaces `schemas/probe-protocol/v0/fixtures/`, with dated notes in IMPLEMENTATION.md §2 and §4.2.
- **Codegen (`tools/codegen.sh`):**
  - Generates pydantic v2 models in the analyzer and type-only `.d.ts` files in the companion. The `.d.ts` files add nothing to the ES5 bundle.
  - `--check` fails on drift.
  - pydantic is the analyzer's first runtime dependency.
- **Frame codecs:**
  - `probe/src/Protocol.h`: JUCE-free, no allocation, no exceptions.
  - `analyzer/.../contracts/probe_frame.py`: the Python codec.
  - `tools/gen_probe_fixtures.py` writes the fixtures independently of both codecs.
- **Tests and CI:**
  - Contract tests live in each component's toolchain: pytest with `jsonschema`, `node:test` with Ajv, and Catch2.
  - `tests/contracts/run.sh` runs them all with both drift checks.
  - There's a new `contracts` CI job.
  - `PROBE_BUILD_PLUGIN=OFF` builds the C++ tests without JUCE.
- **Dependencies (all in `THIRD_PARTY.md`):**
  - pydantic (runtime)
  - jsonschema, datamodel-code-generator, Ajv, ajv-formats, json-schema-to-typescript (dev)
  - Catch2, nlohmann/json (test-only, never linked into the plug-in)

## Testing

- **Analyzer coverage:** 98% of lines and 95% of branches (floor 50%). Generated models are excluded. The only gaps are two guard lines in `probe_frame.py`.
- **Test count:** 606 tests pass, 593 of them new. Most are parameterized, one per fixture:
  - analyzer 374
  - companion 213
  - C++ 4 Catch2 test cases with 92 assertions
  - pass-through 1
  - tools 14
- **Approach:** every valid fixture is accepted and every invalid one rejected at its pointer, in Python and TypeScript. Valid fixtures round-trip through the pydantic models. Frames decode to their sidecars and re-encode to the same bytes, in Python and C++.
- **`run.sh` checks:** it passes from a clean build. When a fixture was broken by hand, each affected language failed and the script exited 1.

## Breaking Changes

None. No producer or consumer of these contracts existed before F2.

## Review Focus

- **Schema content against §4**, especially the mix report (`schemas/mix-report/v0/`) and the MCP tool outputs. Everything from F3 to F8 builds on these.
- **`schemas/probe-protocol/v0/PROTOCOL.md`**: F3 implements the sender and receiver against this layout.
- **The strictness trade-off (goals.md Decision 7):** `additionalProperties: false` means an older reader rejects a newer minor version's fields. It's flagged for review before F12.
- **CI:** the `contracts` job is new and hasn't been checked green (F1 Decision 15). Its first run on this PR is the first real signal.
- **Diff size:** most of the 424 files are fixtures (253) and generated code (92). Generated files are reproduced by `tools/codegen.sh` and needn't be reviewed line by line.

## How to Verify

1. Check out the branch: `git checkout murreyjs/f2-contracts-v0`
2. Install: `(cd analyzer && uv sync)` and `(cd companion && npm ci)`
3. Run the contracts: `tests/contracts/run.sh` (needs uv, Node and CMake)
4. Run the full suites: `(cd analyzer && uv run pytest)` and `(cd companion && npm test)`

---

**For full implementation details, test strategy and documentation:** see [`completion-summary.md`](completion-summary.md) in the feature directory.
