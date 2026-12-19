# F7 Companion Session Snapshot Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Overview

Phase 1 lands the schema bumps, the ADR-007 note and the new dependencies, so parallel branches don't regenerate the same code later. Phase 2 makes the probe's Probe ID automatable. Phase 3 is a spike in Live that checks the unknowns everything else rests on: whether the Probe ID is now readable, how latency and plug-in formats show in the Live API, whether the `[js]` bundle loads, how big a message `[js]` can pass to `[node.script]`, and what a full read and observers cost on a large set. Phases 4 and 5 build the `[js]` reader, observers, patches and probe map against fake LOM trees. Phase 6 builds the service side in Python. Phase 7 builds the link between them and the command handlers. Phase 8 builds the Max patch and checks a Live test set against its expected snapshot. Phase 9 wires MCP `snapshot` if F6 has merged, writes the docs and runs the full check.

The spec is F7 in `docs/IMPLEMENTATION.md` §3. The choices are the Decisions in [goals.md](goals.md).

**Parked, 2026-12-19:** the Dec 18 re-plan moves F7 after F6d. F7 stops partway through Phase 5: its four TDD cycles are committed, and the developer's review of 5d and Phase 5's success criteria are left. It resumes on this branch with Phase 5's review, then the new Phase 5b (locators), then Phases 6–9 (goals.md Decisions 16 to 18).

**Development Approach:** TDD. Fake LOM trees and their expected snapshots are written before the reader. Each patch case is written as an old tree, a change and an expected snapshot before the diff code. The Python store's patch code starts from the RFC 6902 Appendix A examples.

**Time in Live:** Phase 3 and Phase 8, on macOS with the master muted. Phases 1, 2 and 4–7 run offline, and Phase 9 is offline apart from rerunning Phase 8's comparison if code changed. Phase 6 depends only on Phase 1, so it can run while Phases 2–5 wait for time in Live.

### Overall Assessment

- **Complexity:** HIGH. Four components, two schema bumps, a Max patch, and observer-driven patching.
- **Risk:** HIGH. Identity and the Max runtime limits are unproven until Phase 3, and the MCP tool depends on F6.

## Phase 1: Schema bumps, ADR-007 and dependencies

### Goals

- The snapshot schema is at 0.2.0 and the device protocol at 0.2.0, with generated code regenerated (goals.md Decision 4, REQ-2).
- ADR-007 has its dated F7 update (Decision 1, REQ-1).
- The runtime dependencies are installed, listed in `THIRD_PARTY.md`, and the link has a bundling build.

### Approach

- **Fixtures first:**
  - snapshot: add `latency_samples` to a device in the full valid fixture, and add invalid cases for a negative and a non-integer `latency_samples`, with `cases.json` pointers.
  - device-protocol `probe_map`: a valid entry with only `probe_tag`, one with both `probe_tag` and `probe_instance_id`, and a full entry with `chain_index` and `latency_offset_samples`. Invalid cases: an entry with neither id, a tag above 2²⁰ − 1, and a negative offset.
- **Then the schemas:** add the fields with "Added in 0.2.0" descriptions, and the `anyOf` on `probe_map` entries. Set `schema_version` 0.2.0 in the examples the device and service will write.
- **Then** `tools/codegen.sh`, `tools/codegen.sh --check` and `tests/contracts/run.sh`. Check that the generated pydantic model for the `anyOf` entry is usable; if datamodel-codegen makes it awkward, the alternative is two named entry shapes in a `oneOf`, decided here.
- **`docs/contracts/README.md`:** the two version rows, the Versioning exception for relaxing `probe_instance_id` (Decision 4), and that the service, not the device, hashes the snapshot (Decision 11).
- **`docs/ADR.md`:** a dated ADR-007 update recording Decision 1 and its revisit trigger.
- **Dependencies:**
  - Python: `uv add websockets`.
  - Companion: `npm install ws ajv ajv-formats` as runtime dependencies, and `@rollup/plugin-node-resolve`, `@rollup/plugin-commonjs`, `@rollup/plugin-json` and `@types/ws` as dev dependencies. Check each runtime package's `engines` field allows Node 16.
  - `THIRD_PARTY.md` rows for each, and `tools/check_third_party.py` passes.
- **Link bundle:** a second rollup config entry bundles `src/link/main.ts` with its dependencies into `dist/link/link.js` (CommonJS, Node 16 target, schemas inlined as JSON). `ws`'s optional native add-ons (`bufferutil`, `utf-8-validate`) are left out. `npm run build` builds both bundles, and the current `tsc -p tsconfig.link.json` build becomes a type check only.

### Testing

- The new fixtures pass and fail as stated in Python and TypeScript through `tests/contracts/run.sh`, each invalid one at its pointer.
- The existing analyzer, companion and probe contract tests still pass against the regenerated types.
- `npm run build` produces both bundles, `check:es5` passes on the `[js]` bundle, and `node dist/link/link.js` starts and exits cleanly outside Max (the Max API missing is handled with a clear message).

### Success Criteria

- [x] Snapshot 0.2.0 and device-protocol 0.2.0 have fixtures, and the codegen drift check and `tests/contracts/run.sh` pass.
- [x] ADR-007 has its dated F7 update.
- [x] The new dependencies have `THIRD_PARTY.md` rows, and the checker passes.
- [x] The link bundles into one file and starts under Node.

### Explicitly Deferred

- Any device or service behavior (Phases 4–7).

### Rationale

Schema changes regenerate code in two languages, so they land first, as F2 and F4 did. Bundling is set up before link code exists so Phase 7 doesn't fight the build.

### Risk

LOW to MEDIUM: the `anyOf` in generated code.

### Complexity

LOW.

---

## Phase 2: Automatable Probe ID

### Goals

- The probe's Probe ID parameter is automatable, so Live 11 can list it (goals.md Decision 2, REQ-3).

### Approach

- In `ProbeAudioProcessor`'s constructor, drop `withAutomatable (false)`. Keep the parameter ID, name, range and value.
- Update the comments that call it non-automatable (`PluginProcessor.cpp`, `Sender.h`) and the `PROTOCOL.md` note on `probe_tag`.
- `restoreProbeIdParameter()` and its calls from the sender thread stay as they are. Nothing on the audio thread changes.
- Bump the probe's version (patch level), since a saved set may now show the parameter.

### Dependencies

- None. Can run alongside Phase 1.

### Testing

- `IdentityTest.cpp`: the parameter is automatable, still named "Probe ID", and still holds the tag (red first, by flipping the existing `CHECK_FALSE`).
- `SenderTest.cpp`'s "a host write to Probe ID is put back" still passes.
- The full probe suite, pluginval at strictness 5 (VST3 and AU builds), and the bit-exact harness host test.

### Success Criteria

- [x] Probe ID is automatable, and the identity and host-write tests pass.
- [ ] pluginval and the harness host test pass.

### Explicitly Deferred

- Checking it in Live (Phase 3). AU in Live (F12).

### Rationale

One flag, but it's on the plug-in the user's sets already contain, so it lands alone and before the spike that needs it.

### Risk

LOW in code. Whether Live shows the parameter is Phase 3's question.

### Complexity

LOW.

---

## Phase 3: Spike in Live (developer time in Live)

### Goals

- Answer the unknowns that Decisions 2, 5, 6, 7 and 8 assume, before the reader is built, and record them in `phase-3-results.md`.

### Approach

A throwaway spike patch in `tests/live/spikes/` (a `[js]` script and a `[node.script]` script, not part of the device) runs these checks in Live 11 on macOS with Phase 2's probe build:

1. **Identity:** a probe on two tracks. Does "Probe ID" show on the device without Configure Mode, and in `device.parameters`? What do `value`, `min`, `max`, `is_quantized` and `str_for_value` return? Does the decoded tag (Decision 2) equal the `probe_tag` from the capture CLI's handshake?
2. **Latency:** is `latency_in_samples` observable, and does it fire when Lookahead changes? With a Compressor inside an Audio Effect Rack, does the rack's `latency_in_samples` include it (Decision 5)?
3. **Plug-in format:** with a VST2 and a VST3 plug-in loaded, which Live API property, if any, tells them apart (Decision 6)?
4. **Routing and mixer:** `output_routing_type.display_name`, `output_routing_channel.display_name`, sends on a return and on the master, and mute and solo on the master.
5. **`[js]` bundle:** the F1 `dist/lom/companion.js` loads in `[js]` and prints its version (deferred from F1). `JSON`, `Task` and `LiveAPI` are present.
6. **Message size:** send JSON strings of 10 KB, 100 KB and 1 MB from `[js]` to `[node.script]` and back. Record whether they arrive intact, how long they take, and Live's memory before and after 100 round trips (Decision 8).
7. **Cost (§6 Q12):** on a large set (at least 32 tracks and 150 devices, built from Live's own devices), time a full walk that reads every parameter's value and `str_for_value`. Register a value observer on every parameter, record the count and registration time, then play the set for 60 s with the master muted and record CPU and any dropouts.

### Dependencies

- Phase 2's probe build. Phase 1's bundle for check 5.

### Testing

- The results are the test. Each check has a pass or fail line and its numbers in `phase-3-results.md`.

### Success Criteria

- [x] All seven checks have recorded results.
- [x] Every Decision they bear on is confirmed, or changed in goals.md with the developer's approval. Decisions 2 and 6 are confirmed. Decisions 5, 7 and 8 were changed, and Decision 15 was added, all approved on 2026-12-14 and 2026-12-16 (`phase-3-results.md`).

### Explicitly Deferred

- The real device (Phases 4–8). The spike patch isn't reused, only its findings.

### Rationale

F3 showed that the Live API's real behavior differs from the docs (the hidden parameter). Building the reader on unverified assumptions would risk rewriting Phases 4–7.

### Risk

HIGH: identity may still fail (see Decision Points).

### Complexity

LOW to MEDIUM.

---

## Phase 4: Read-only wrapper, fake LOM and full snapshot

### Goals

- `src/lom/` reads a full snapshot that validates against snapshot 0.2.0, from fake LOM trees under Node (REQ-4, REQ-5, goals.md Decisions 6 and 7).

### Approach

- **Live API interface** (`src/lom/live.ts`): a small interface over `LiveAPI` with `get(path, prop)`, `getChildren`, `call` and `observe`, and one implementation for Max's `LiveAPI`. All `src/lom/` code uses the interface.
- **Read-only wrapper** (`src/lom/readonly.ts`): wraps the interface and throws on any `set` or `call` not on Decision 7's list. It's the only way the rest of `src/lom/` reaches Live.
- **Fake LiveAPI** (`test/fakes/fake-live.ts`): reads a fake tree from `companion/fixtures/lom/<name>.json`, answers `get`, `call` (`str_for_value` from a display map in the tree) and child lists, records every call, and can change a property and fire its observers (used in Phase 5).
- **Fake trees:** empty set, small mixed set (audio, MIDI, group with children, two returns with sends, master), plug-ins with exposed parameters (VST3, AU), and probes (plain, after a Compressor with 480 samples latency, inside a two-chain rack, after that rack, duplicated tag). Shapes follow Phase 3's findings: the wrapped routing JSON, a rack that reports 0 latency, and the master's missing properties.
- **Reader** (`src/lom/snapshot.ts`): builds the generated `Snapshot` type by Decision 6's sources, including `latency_samples`. ES5 only: plain objects and arrays, no `Map` or `Set`. Phase 3 details:
  - Routing comes from `JSON.parse(raw)[property].display_name`.
  - The master has no routing, mute or solo.
  - `PluginDevice` is reported as `vst3`.
  - The read re-points one shared object by path, not by id.
- **Slices** (Decision 7): the full read runs as a resumable job that a `Task` advances a few milliseconds at a time. The scheduler sits behind the Live API interface, so tests run it to completion synchronously.
- **Diagnostics plumbing** (Decision 15): the `diagnostic` schema and fixtures go into device-protocol 0.2.0, then codegen. `src/lom/diagnostics.ts` deduplicates codes, keeps counts and first and last times, and limits each code to one message a minute. Phase 4's checks: `D5.rack_reports_latency`, `D6.unknown_class`, `D6.routing_shape`, `D6.untested_version`, `D8.snapshot_large` and `D7.full_read_slow`.
- **Entry point:** `main.ts` builds the snapshot on `bang` from `live.thisdevice` and sends it as a `snapshot` message at revision 0 through outlet 0 as JSON text.

### Dependencies

- Phase 1 (types). Phase 3's findings for the fake tree shapes.

### Testing

- For each fake tree, the snapshot validates against `snapshot.schema.json` with Ajv and equals `companion/fixtures/lom/<name>.expected.json`.
- The wrapper throws on a disallowed `set` and `call`, and allows each listed one.
- A full read of every fake tree records no `set` or `call` outside the list.
- `check:es5` passes on the bundle.
- The sliced read gives the same snapshot as reading in one pass, and no slice runs longer than its budget on the fake clock.
- Each Phase 4 diagnostic fires on a tree built to break its limit, and stays quiet on the standard trees. Deduplication and the one-a-minute limit work.

### Success Criteria

- [x] Each fake tree's snapshot validates and equals its expected file.
- [x] The read-only tests pass.
- [x] The `[js]` bundle passes `check:es5`.
- [x] The sliced read and the Phase 4 diagnostics tests pass.

### Explicitly Deferred

- Observers, patches and the probe map (Phase 5). The link (Phase 7).

### Rationale

The full read is what every later piece diffs against, so it's built and pinned first.

### Risk

MEDIUM: the fakes are only as good as Phase 3's notes. Phase 8 checks the real thing.

### Complexity

MEDIUM.

---

## Phase 5: Observers, patches and probe map

### Goals

- The device sends a `snapshot_patch` per flush when the set changes, and a `probe_map` with tags and latency offsets (REQ-6, REQ-7, goals.md Decisions 3, 5 and 7).

### Approach

- **Observers** (`src/lom/observe.ts`): registers Decision 7's observers. Each callback marks a dirty item (a parameter, a track's mixer, a track's device list, the track lists, the set info). Structural changes drop and re-register the affected observers.
- **Flush:** a `Task` (behind the Live API interface, so tests drive it) runs at most every 100 ms when something is dirty. Parameter values come from the callbacks, and display strings from `str_for_value` on each observer's own object (Decision 7). Structural changes re-read the affected parts, and registering or releasing observers runs in slices.
- **Diff** (`src/lom/diff.ts`): compares old and new snapshots and emits RFC 6902 `add`, `remove` and `replace`, with arrays diffed by position. JSON Pointer escaping for `~` and `/` in names. Each flush with a non-empty diff sends one `snapshot_patch` with `base_revision` and `revision` = base + 1.
- **Probe map** (`src/lom/probes.ts`): finds probes by Decision 3, decodes the tag by Decision 2 (display string first, then value), and sums the effective latency before each one, where a rack's is its longest chain's total (Decision 5, updated 2026-12-14). Sends `probe_map` on load and whenever an entry changes. Probes in racks are logged, not mapped. Two probes with the same tag are both sent, and the service reports the clash.

### Dependencies

- Phase 4.

### Testing

- Patch cases on the fake trees: a parameter value, mute, solo, rename, routing, send level, tempo and loop, add, remove and reorder a device, and add and remove a track. In each, applying the emitted patch (with a small test-only RFC 6902 apply) to the old snapshot equals a fresh full read of the changed tree, and the result validates.
- One parameter change gives exactly one `replace`.
- Several changes within 100 ms give one patch and one revision.
- Each patch case is written to `schemas/fixtures/`-style files under `companion/fixtures/patches/<tree>/` (patch and new, with the tree's expected snapshot as the base), which Phase 6's Python store also replays.
- Probe map: tags from display strings and from 0–1 and real-range values, the 480-sample offset after the Compressor, the longest-chain offset after a two-chain rack (and a new map when a chain's latency changes), a rack probe left out, a duplicated tag sent twice, and a new `probe_map` after a latency change.
- The read-only check over every case.

### Success Criteria

- [ ] Every patch case applies to give the fresh snapshot.
- [ ] Coalescing and revision numbering behave as stated.
- [ ] The probe map tests pass, including the latency change.
- [ ] `D2.tag_fallback`, `D7.callback_rate` and `D7.flush_slow` fire in tests.

### Explicitly Deferred

- Sending over the link (Phase 7). The cost fallback was dropped in Phase 3 (Decision 7).

### Rationale

Patches are F7's hardest code, and the fake LOM's ability to fire observers makes them testable without Live.

### Risk

MEDIUM: observer re-registration after structural changes is easy to get wrong (see Risk Mitigation).

### Complexity

HIGH.

---

## Phase 5b: Locators (added 2026-12-19)

### Goals

- The snapshot carries Live's locators, and changes to them send patches, so F6d's investigation tools can measure by section (REQ-16, goals.md Decision 17).

### Approach

- **Schema:** `set.locators[]` with `name` and `time_beats`, optional, sorted by time. It goes into snapshot 0.2.0 if that version hasn't left this branch, or a 0.3.0 bump otherwise. Fixtures first, then `tools/codegen.sh`, and the `docs/contracts/README.md` row.
- **Reader** (`src/lom/snapshot.ts`): the set's step also reads `song.cue_points`, each one's `name` and `time`, and sorts them by time. Fake trees gain cue points, and their expected snapshots follow.
- **Observers** (`src/lom/observe.ts`): `cue_points` on the song, and `name` and `time` on each cue point, all in the set's scope. A change re-reads the locators in the flush, drops and re-registers the cue point observers, and patches `/set/locators`.

### Dependencies

- Phase 5, and its review.

### Testing

- Expected snapshots with locators, and none for a set without them.
- Patch cases with fixtures: add, move, rename and remove a locator. Each applies to give a fresh read, and the observers left match a fresh load.
- The read-only check: no `call` on a cue point (`jump` stays outside the list).

### Success Criteria

- [ ] Snapshots with and without locators validate and equal their expected files.
- [ ] The four locator patch cases apply to give the fresh snapshot.
- [ ] `tests/contracts/run.sh` and `tools/codegen.sh --check` pass.

### Explicitly Deferred

- Using a locator as a capture section in `listen` (F8). Turning beats into seconds is the service's job, with the set's tempo.

### Rationale

Locators are set-level data like tempo and loop, and the observer scopes from 5d already handle a list that changes. Landing them before Phase 6 means the Python store and `snapshot_output` handle them from the start.

### Risk

LOW. `CuePoint` `name` and `time` are listed as observable in the LOM docs, but Phase 8 is the first check in Live.

### Complexity

LOW.

---

## Phase 6: Service side (Python)

### Goals

- `mixcompanion.session` has the device server, the snapshot store, patch application, the probe-map join and `snapshot_output`, plus `mixcompanion session serve` (REQ-10, REQ-11, goals.md Decisions 11 and 12).

### Approach

- **Patch** (`session/jsonpatch.py`): all six RFC 6902 operations on JSON values, never changing the input in place. Errors raise one exception type with the failing operation's index.
- **Store** (`session/store.py`): holds the snapshot, its revision, its hash (`snapshot_hash`) and the latest probe map. It takes a full `snapshot` (replaces), or a `snapshot_patch` (applies if `base_revision` matches, then validates with the generated model, and otherwise asks for a full snapshot). `snapshot_output(detail)` builds the `SnapshotOutput` model: the summary has tempo, time signature, loop, locators (Phase 5b) and each track's ref, kind and device names.
- **Probe-map join** (`session/probes.py`): given probe-map entries and the connected probes' handshakes (UUID and tag), returns `{probe_instance_id: (track_ref, latency_offset_samples)}`, and lists tags with no connected probe, connected probes with no entry, and tag clashes.
- **Server** (`session/link.py`): `websockets` server on `127.0.0.1:47801`. It requires `hello` first, validates each message with the generated `DeviceMessage` model, feeds the store, and has `send_command(message) -> ack or error` with a timeout, matched by `correlation_id`. A new connection replaces the old one.
- **CLI:** `mixcompanion session serve [--port N] [--snapshot-out PATH] [--probe-map-out PATH] [--diagnostics-out PATH]` runs the server and writes the files on every change (atomically, through a temp file and rename). Ctrl-C stops it cleanly.
- **Diagnostics** (Decision 15): `session/diagnostics.py` appends the device's `diagnostic` messages and the service's own to the JSONL file. The service raises `D2.tag_unmatched` and `D7.patch_rejected`. `mixcompanion session diagnostics PATH` prints one line per code: count, first and last seen, worst observed value against the limit.

### Dependencies

- Phase 1. Phase 5's patch fixtures for the cross-language replay (the replay test can land when they exist).

### Testing

- RFC 6902 Appendix A examples and the errors they define.
- Store: full snapshot, patch in order, revision gap and invalid result both ask for a full snapshot, hash updates, and `snapshot_output` for both details validates against `snapshot-output.schema.json`.
- Replays every `companion/fixtures/patches/` case and gets the same result as the TS side.
- Join: matched, missing, extra and clashing probes.
- Server (in-process client with `websockets`): `hello` is required first. A message that fails validation is logged and the connection closed, since `error` is a device-to-service message only. Command round trips work, including the timeout, and a new connection replaces the old one.
- CLI: `main(argv)` writes all three files from a scripted client, and `session diagnostics` summarizes a fixture file.
- `D2.tag_unmatched` and `D7.patch_rejected` fire in tests.

### Success Criteria

- [ ] The patch, store, join and server tests pass, and the Python store replays every TS patch case.
- [ ] `snapshot_output` validates for both details.
- [ ] `mixcompanion session serve` writes the snapshot and probe map files.

### Explicitly Deferred

- The MCP tool (Phase 9 or F6). Using the join inside capture (F8).

### Rationale

The service side depends only on the schemas, so it can be built while the device phases wait for time in Live.

### Risk

LOW.

### Complexity

MEDIUM.

---

## Phase 7: Link and commands

### Goals

- The Node half carries messages between `[js]` and the service, both halves enforce the allowlist, and the transport handlers and `transport_state` work against the fake LOM (REQ-8, REQ-9, goals.md Decisions 8, 9 and 10).

### Approach

- **Node link** (`src/link/`): `client.ts` connects with `ws` to `ws://127.0.0.1:47801`, reconnects with exponential backoff (up to 5 s), sends `hello` with the device, Live and Max versions, and validates every message both ways with Ajv against `device-message` and `service-message`. A failing service message is answered with `error` `invalid_message` (when it has a `correlation_id`) and not passed on. Messages between `[js]` and Node cross as chunks of at most 8,192 UTF-16 code units, each carrying the message id, index and count (Decision 8). An incomplete message is dropped with an `error` and `D8.chunk_incomplete`, and a running total of bytes crossed raises `D8.bytes_crossed`. `max.ts` is the thin Max API adapter (`max-api` is only present in Max, so it's loaded lazily and faked in tests). On connect, it asks `[js]` for a full snapshot and probe map, so a service restart gets the current state.
- **`[js]` dispatcher** (`src/lom/commands.ts`): handles `request_snapshot`, `set_loop`, `play`, `stop` and `status`, and answers any other type with `unknown_command`. Live API failures become `live_api_error`. Every success sends `ack`, and `request_snapshot` sends the snapshot with the request's `correlation_id`.
- **Transport state:** observers on `is_playing`, `loop`, `loop_start` and `loop_length` send `transport_state` with `current_song_time` at that moment.

### Dependencies

- Phases 5 and 6.

### Testing

- Dispatcher under the fake LOM: each allowed command makes exactly its allowed `set` or `call`, every other type (including made-up writes such as `set_parameter`) gets `unknown_command`, and a thrown Live API error gives `live_api_error`.
- Link unit tests with a fake Max adapter: validation both ways, `invalid_message`, and backoff timing with a fake clock.
- Chunking: a 1 MB snapshot with multibyte characters splits and reassembles intact both ways, no chunk exceeds 32,767 bytes of UTF-8, and a missing or duplicated chunk gives `D8.chunk_incomplete`.
- **Integration** (companion test that starts `mixcompanion session serve` with `uv run`): fake `[js]` plus the real link against the real Python server. `hello`, full snapshot, patches, a dropped patch triggering `request_snapshot`, the probe map join, every command round trip, and reconnect after a server restart. Skipped with a message when `uv` isn't available.
- The link bundle runs its smoke test under Node 16 when `nvm` has it, and the result is recorded.

### Success Criteria

- [ ] The allowlist tests pass in both halves.
- [ ] The integration test passes end to end.
- [ ] The read-only check over the whole run records no disallowed `set` or `call`.

### Explicitly Deferred

- `listen` and capture driven through the link (F8).

### Rationale

Both halves exist by now, so the link is tested with real sockets rather than mocks.

### Risk

MEDIUM: the cross-language integration test needs both toolchains in one run.

### Complexity

MEDIUM.

---

## Phase 8: Device patch and Live test set (developer time in Live)

### Goals

- The device runs in Live, and the snapshot of a known test set matches its expected file (REQ-12, REQ-13, goals.md Decisions 13 and 14).

### Approach

- **Patch** (`companion/device/companion.maxpat`): `live.thisdevice` → `[js companion.js]`, whose outlet goes to `[node.script link.js @autostart 1]` and back. A comment shows the link state and the last `status` text. The `README` gives the steps to save it as a development `.amxd` that loads the bundles from `companion/dist/`.
- **Test set** (`tests/live/f7-known-devices.als`): an audio track with EQ Eight and a probe, a track with a Compressor (Lookahead 10 ms) then a probe, a MIDI track with a VST3 instrument, a group with two children, a return with Reverb and sends from two tracks, three locators (added 2026-12-19, Phase 5b), and the companion on the master.
- **Comparison** (`tools/compare_snapshot.py`, Decision 14): the snapshot from `mixcompanion session serve --snapshot-out` against `tests/live/f7-known-devices.expected.json`, and the probe map against its expected file (tags differ per machine, so it checks track, chain index and offset).
- **Smoke checklist** in `tests/live/README.md`, each step with its expected result:
  1. Load the set and check the comparison passes.
  2. Change a parameter, mute a track, rename a track, add and remove a device, add, move and rename a locator, and check each patched snapshot equals a fresh `request_snapshot`.
  3. Change the Compressor's Lookahead and check the probe map's offset changes.
  4. Run play, stop and set loop once from a scripted client.
  5. Restart the service and check the device reconnects and resends.
  6. Run `mixcompanion session diagnostics` on the session's file: nothing at `warn` on the test set, apart from findings recorded in `phase-8-results.md`.
- Record the §6 Q12 numbers again on the large set from Phase 3, now with the real device, in `phase-8-results.md`.

### Dependencies

- Phase 7.

### Testing

- `tools/compare_snapshot.py` has unit tests (ids ignored, number tolerance, readable diffs).
- The checklist in Live, results in `phase-8-results.md`.

### Success Criteria

- [ ] The device loads in Live and sends a snapshot that validates.
- [ ] The test set's snapshot matches its expected file, and the probe map matches.
- [ ] Each smoke checklist step passes.
- [ ] §6 Q12 numbers from the real device are recorded.

### Explicitly Deferred

- Windows in Live (before F12). AU probes in Live (F12). A frozen `.amxd` (F12).

### Rationale

The fake LOM can only be as right as its author. The expected-file comparison is §5's gate for the device.

### Risk

MEDIUM: real Live API behavior differing from the fakes. Any difference goes back into the fakes as a new case.

### Complexity

MEDIUM.

---

## Phase 9: MCP wiring, docs and final check

### Goals

- MCP `snapshot` is registered, or its registration is deferred to F6 and recorded (REQ-14, goals.md Decision 12).
- The docs in goals.md Documentation Requirements exist, and every goals.md Success Criterion holds when checked locally.

### Approach

- If F6 has merged: rebase, register `snapshot` on its server with `snapshot_output`, and add a scripted MCP client test that gets both details from a store fed with a fixture snapshot. Otherwise: add the dated F7 note in `docs/IMPLEMENTATION.md` §3 that the tool's registration and the "Usable" validator check move to F6, and add it to F6's notes in `kb/start-feature.md` Appendix B.
- *Updated 2026-12-19:* F6 has merged (main was merged into this branch on 2026-12-19), so Phase 9 registers the tool. Claude Code is its only client (goals.md Decision 18). The client test also checks that the snapshot serves F6d's investigation tools: both details carry tempo and locators, the track refs and names match F6d's capture folder for the same set, and the full detail fits F6d's tool result budget.
- Write the docs listed in goals.md, including the dated §6 Q1, Q2 and Q12 updates.
- Run `check-md` on every changed Markdown file.
- Run the full local check list: companion `build`, `test`, `lint`, `typecheck`, `check:es5`; analyzer pytest with coverage, ruff, pyright; `tests/contracts/run.sh`; `tools/codegen.sh --check`; `tools/check_third_party.py`; the probe's Catch2 tests and pluginval.

### Dependencies

- Phases 1–8. F6, for the optional wiring.

### Testing

- The full local check list above, plus the MCP client test if F6 has merged.

### Success Criteria

- [ ] MCP `snapshot` works from a scripted client, or its deferral is recorded in `docs/IMPLEMENTATION.md` and Appendix B.
- [ ] The docs are written and `check-md` passes on them.
- [ ] Every goals.md Success Criterion holds when checked locally.

### Explicitly Deferred

- A green CI run (F1 Decision 15).

---

## Risk Mitigation

### Probe ID still hidden in Live

Live 11 may still leave an automatable Probe ID out of the device's parameters, or give a value that can't be decoded.

#### Mitigation

Phase 3 checks it before any reader code. Phases 4, 6 and 7 don't depend on identity, so they continue either way. The Phase 3 decision point lists the next options for the developer.

### Observer cost on large sets

Thousands of `LiveAPI` observers in `[js]` may be slow to register or cost CPU while playing (§6 Q12).

#### Mitigation

Phase 3 measures it with a throwaway script before Phase 5 commits to per-parameter observers. Decision 7's fallback (timer re-reads for the selected track, full reads on request) is ready if needed.

### Observer re-registration bugs

After a device or track is added or removed, stale observers may fire for the wrong item or new items may go unobserved, so patches drift from the real set.

#### Mitigation

Every structural patch case in Phase 5 also changes a value after the structural change and checks that the patch is correct. The service asks for a full snapshot whenever a patched snapshot fails validation, so drift is bounded. Phase 8's checklist compares patched and fresh snapshots in Live.

### Max symbol growth

Each full snapshot crosses as one interned Max symbol that's never freed (Decision 8).

#### Mitigation

Phase 3 measures memory growth. Full snapshots are sent only on load, on request and on link reconnect. If growth matters, the JSON is chunked.

### Merge conflicts with F6

F6 also changes `analyzer/pyproject.toml`, `uv.lock`, `THIRD_PARTY.md` and probably the MCP schemas, and regenerates code.

#### Mitigation

Phase 1 lands the schema bumps and dependencies early. If F6 merges during F7, rebase at the next phase boundary, rerun `tools/codegen.sh`, and resolve `uv.lock` with `uv lock`, never by hand.

## Decision Points

### After Phase 3

- **Identity works:** continue as planned.
- **Probe ID still hidden or undecodable:** stop and ask the developer. Options: a parameter whose display string carries the tag on a visible, automatable parameter with a wider range; the probe reading its own track name if JUCE's VST3 host context gives it (`IInfoListener` track properties, which Live may provide); or shipping F7 without `probe_map` and moving identity on to F8. Phases 4, 6 and 7 can continue meanwhile.
- **Observers too costly:** the developer picks between full observation with a longer flush interval and Decision 7's fallback.
- **Any other Decision contradicted** (rack latency, plug-in format, message size): update goals.md with the developer before Phase 4.

### After Phase 6

- If F6 has merged by now, rebase before Phase 7 so the link and store sit on F6's service layout.

### After Phase 8

- If the real snapshot differs from the expected file because a fake tree was wrong, fix the fake, add the case, and rerun Phases 4–5's tests before Phase 9.

## Notes

- The fake trees listed are minimums. Add a tree whenever Phase 3 or Phase 8 shows a Live API shape the fakes don't cover.
- Phase 6 needs only Phase 1, and Phase 2 needs nothing, so both can run in parallel with other phases.
