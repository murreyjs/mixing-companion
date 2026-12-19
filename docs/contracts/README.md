# Contracts

Every message that crosses a component boundary is defined once, as a JSON Schema (2020-12) in [`/schemas`](../../schemas/). The probe's binary frames are defined in [PROTOCOL.md](../../schemas/probe-protocol/v0/PROTOCOL.md). The schemas are the source of truth: types in the analyzer and companion are generated from them, and fixtures shared by every language pin down what each one accepts. This page explains how the pieces fit together. What each contract must contain is in [IMPLEMENTATION.md §4](../IMPLEMENTATION.md#4-contracts-to-pin-down-first).

## Index

| Contract | Folder | Between | Top-level schemas |
| --- | --- | --- | --- |
| Mix report (§4.1) | [`mix-report/v0`](../../schemas/mix-report/v0/) | analyzer → LLM, report views | `mix-report`, plus [`examples/`](../../schemas/mix-report/v0/examples/) |
| Snapshot (§4.3) | [`snapshot/v0`](../../schemas/snapshot/v0/) | device → service → LLM | `snapshot`, `track-ref` |
| Device protocol (§4.3) | [`device-protocol/v0`](../../schemas/device-protocol/v0/) | device ↔ service over WebSocket | one schema per message; `device-message` and `service-message` accept any message in that direction |
| Probe protocol (§4.2) | [`probe-protocol/v0`](../../schemas/probe-protocol/v0/) | probe ↔ analyzer over a local stream | [PROTOCOL.md](../../schemas/probe-protocol/v0/PROTOCOL.md) for framing and audio frames; one schema per JSON message; `probe-message` and `analyzer-message` accept any message in that direction |
| MCP tools (§4.4) | [`mcp/v0`](../../schemas/mcp/v0/) | MCP server ↔ LLM client | `<tool>-input` and `<tool>-output` for each of the seven tools |

Each schema's `$id` is `https://mixcompanion.invalid/schemas/<contract>/v0/<name>.schema.json`. The `.invalid` domain never resolves. Schemas reference each other with relative `$ref` (the mix report uses the snapshot's `track_ref`, for example), and every validator loads all schemas from disk, so nothing is fetched.

The service → device direction holds only the commands IMPLEMENTATION.md §4.3 allows (play, stop, set loop, request snapshot and status). `service-message` rejects anything else, so the product can't send a write to the Live set (ADR-001, ADR-004).

## Versioning

- Top-level documents and messages carry `schema_version`, matching `^0\.\d+\.\d+$`. v0 starts at `0.1.0`.
- Additive changes (a new optional field or enum value) bump the minor version. Anything else breaking goes in a new `v<n>/` folder.
- Objects set `additionalProperties: false` in v0, so a typo fails early. As a result, an older reader rejects a newer minor version's fields. That's fine while every producer and consumer lives in this repo, and is revisited before F12.
- The probe's binary frame has its own `version` byte, which changes only when the layout changes ([PROTOCOL.md § Versioning](../../schemas/probe-protocol/v0/PROTOCOL.md#versioning)).
- The current version of each contract is the `schema_version` its producer writes. Each minor bump is listed below and noted in the schema's field descriptions ("Added in 0.2.0").

| Contract | Version | Change |
| --- | --- | --- |
| Mix report | 0.1.0 | First version (F2). |
| Mix report | 0.2.0 | Adds the optional `transients.strength_db`, the median attack-to-sustain ratio in dB ([measurements](../measurements.md#transients)). The analyzer writes 0.2.0 from F4. |
| Mix report | 0.3.0 | Adds the optional `detail.band_energies` (31 bands) and `detail.region_energies` (ten octave regions). The default report's `band_energies` is now empty, and the full bands are in `detail` (§4.1 budget). Finding keys follow the [key format](#finding-keys). The analyzer writes 0.3.0 from F5. |
| Mix report | 0.4.0 | Adds the optional `meta.goal_targets`, the goal as measurable targets the user agreed to (§6 Q8). The analyzer writes 0.4.0 from F6. |
| Snapshot | 0.2.0 | Adds the optional `Device.latency_samples`, the Live API's `latency_in_samples`. Offline snapshots leave it out. The companion writes 0.2.0 from F7. |
| Device protocol | 0.2.0 | `probe_map` entries add `probe_tag`, `chain_index` and `latency_offset_samples`, and `probe_instance_id` becomes optional: an entry needs it or `probe_tag`. Adds the `diagnostic` message (device to service), which reports a failed assumption check. The companion writes 0.2.0 from F7. |
| MCP tools | 0.1.0 | First version (F2). |
| MCP tools | 0.2.0 | `validate_suggestions`: a suggestion's optional structured `value`, `finding_ids` may be empty (so an uncited suggestion is rejected as `uncited` instead of failing the call), and the `range_unchecked` note. `analyze_files`: the optional `master_path`, `tempo` and `goal_targets`. The server writes 0.2.0 from F6 ([mcp.md](../mcp.md)). |

- **Exception, device protocol 0.2.0 (F7):** making `probe_instance_id` optional relaxes a required field, which is breaking in general. It is a minor bump rather than a `v1/` folder because no producer of `probe_map` existed before F7 and every consumer lives in this repo. The device can read only a probe's tag, never its UUID, so it couldn't fill the 0.1.0 field.
- The tag-or-UUID rule is written as `if`/`then` rather than `anyOf`, so codegen keeps one entry type in each language. Pydantic and the TypeScript types don't enforce it; schema validation does.
- Rules JSON Schema can't express, such as unique finding IDs or every cited `track_ref` existing in the snapshot, aren't in the schemas. The report builder (F5) and validator (F6) own them.

## Finding keys

A mix report finding's `key` identifies the same problem across re-measures, so F9 can match findings between two reports. Its format is frozen:

```text
<type>:<measure>:<tracks>[:<region>]
```

- `<type>` and `<measure>` are the finding's `type` and `measure`.
- `<tracks>` is the tracks' `lom_id`s in ascending numeric order, joined by `+`. Offline ids are negative, such as `-1000` for the master.
- `<region>` is the octave region label (`31.5`, `63` … `16000`). Only band findings have it.

Examples: `masking:band_overlap:11+14:63`, `stereo:width:3`, `reference_delta:energy_db:3:4000`. A key never holds a value or a severity, and keys are unique within a report. The `id` (`f1`, `f2` …) is report-local and follows the ranking. See [findings.md](../findings.md#keys-ranking-and-rounding).

## Snapshot hash

The mix report's `meta.snapshot_hash` identifies the snapshot the report was measured against. Everything that hashes a snapshot (the analyzer, and the MCP service in F6) must compute it the same way. The companion doesn't hash: the service hashes the snapshots it receives (F7 goals.md Decision 11). The steps:

1. Take the snapshot as JSON, leaving out absent fields (the snapshot schema has no nullable fields). A snapshot built in code and the same one read back from a file must give the same JSON.
2. Write it as canonical JSON, following [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) for the values a snapshot holds: object keys sorted, no whitespace, strings escaped only where JSON requires it, and numbers in JavaScript form. A whole-number float is written as an integer (`120.0` as `120`, `-0.0` as `0`), and other floats in shortest round-trip form. NaN and infinities are refused.
3. Encode it as UTF-8, take its SHA-256, and write `sha256:` followed by the 64 lowercase hex digits.

The Python version is [`analyzer/src/mixcompanion/session/hashing.py`](../../analyzer/src/mixcompanion/session/hashing.py), and its tests are the reference for other implementations.

## Fixtures

All fixtures live under [`schemas/fixtures/`](../../schemas/fixtures/):

```text
schemas/fixtures/
├── valid/<contract>/v0/<schema-name>/<case>.json      must validate
└── invalid/<contract>/v0/<schema-name>/
    ├── <case>.json                                   must be rejected
    └── cases.json                                    where and why each case fails
```

The folder name says which schema a fixture is checked against: `valid/device-protocol/v0/play/ok.json` is checked against `schemas/device-protocol/v0/play.schema.json`. The documentation examples in `schemas/<contract>/v0/examples/` are checked as valid fixtures for that contract's main schema.

Each schema has at least a minimal and a full valid fixture. Each invalid fixture breaks exactly one rule, and its `cases.json` entry gives the JSON Pointer where the error is reported:

```json
{
  "missing-correlation-id.json": {
    "pointer": "",
    "reason": "commands carry a correlation_id"
  }
}
```

Python and TypeScript must each report an error at that pointer. This stops an invalid fixture from passing for the wrong reason.

Fixture values only illustrate shape; the schema doesn't check them against the analyzer. The hand-written mix report fixtures from F2 predate the [octave regions](../findings.md#octave-regions), so their `band_hz` values don't match a region's real edges: `full.json` gives region 63 as 60–120 Hz, but it spans 44.7–89.1 Hz. Use `default-summary.json` for values the analyzer would produce.

### Probe frame fixtures

Binary frames are in `{valid,invalid}/probe-protocol/v0/frame/`. Each `<case>.bin` is a byte stream with a `<case>.expected.json` sidecar:

- A valid sidecar lists every decoded frame. Floats are written as IEEE 754 bit patterns in hex (8 digits for `f32`, 16 for `f64`), so NaN payloads, signed zeros and denormals compare exactly.
- An invalid sidecar gives the decode error code from [PROTOCOL.md § Decode errors](../../schemas/probe-protocol/v0/PROTOCOL.md#decode-errors).

[`tools/gen_probe_fixtures.py`](../../tools/gen_probe_fixtures.py) writes them. It packs bytes itself, independent of the codecs it tests. Edit the script, not the `.bin` files, and rerun it:

```sh
python3 tools/gen_probe_fixtures.py           # rewrite the fixtures
python3 tools/gen_probe_fixtures.py --check   # fail if the committed fixtures differ
```

## Generated code

[`tools/codegen.sh`](../../tools/codegen.sh) generates types from every schema:

| Language | Tool | Output |
| --- | --- | --- |
| Python | `datamodel-code-generator` | pydantic v2 models in `analyzer/src/mixcompanion/contracts/generated/` |
| TypeScript | `json-schema-to-typescript` | type-only `.d.ts` files in `companion/src/contracts/generated/`, which add nothing to the ES5 `[js]` bundle |

Don't hand-edit the output. After changing a schema, regenerate and commit the result:

```sh
tools/codegen.sh           # needs `uv sync` in analyzer/ and `npm ci` in companion/
tools/codegen.sh --check   # fail if the committed code is stale
```

C++ only reads probe frames. Its codec is the hand-written, JUCE-free [`probe/src/Protocol.h`](../../probe/src/Protocol.h); the Python codec is `analyzer/src/mixcompanion/contracts/probe_frame.py`.

## Running the contract tests

One command runs everything and fails if any step fails:

```sh
tests/contracts/run.sh
```

| Step | What it checks |
| --- | --- |
| Codegen drift | `tools/codegen.sh --check` |
| Frame fixture drift | `tools/gen_probe_fixtures.py --check` |
| Python (`analyzer/tests/contracts/`) | `jsonschema` accepts every valid fixture and rejects every invalid one at its pointer; valid fixtures round-trip through the generated pydantic models; frames decode to their sidecars and re-encode to the same bytes |
| TypeScript (`companion/test/contracts/`) | Ajv does the same valid and invalid checks; the generated types compile |
| C++ (`probe/tests/contracts/`) | `Protocol.h` decodes every frame fixture to its sidecar and re-encodes it to the same bytes |

It needs uv, Node with the companion's `node_modules` (`npm ci`), CMake 3.22+ and a C++20 compiler. The C++ step configures the probe with `-DPROBE_BUILD_PLUGIN=OFF`, which builds only the contract tests and doesn't fetch JUCE, into `build/contracts/`. Set `CONTRACTS_BUILD_DIR` to build somewhere else, and `FETCHCONTENT_BASE_DIR` to reuse a download cache. The `contracts` job in [CI](../../.github/workflows/ci.yml) runs the same script.
