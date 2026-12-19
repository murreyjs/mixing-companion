# F7 Companion Session Snapshot Goals

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Quick Summary

F7 builds the Max for Live companion device's read side. It reads the Live set through the Live API, sends the service a full snapshot on load and JSON Patches as the set changes, and maps each probe to its track with its latency offset. It also builds the WebSocket link between the device and the service, and a snapshot store in the service that is ready for the MCP `snapshot` tool.

## Executive Summary

The analyzer knows only what the probes send and what the snapshot says. Until F7, snapshots are synthetic (F4 Decision 11) and probes are identified by UUID only, so a report can't name real tracks or devices, and the validator can't check a suggestion against the real set. F7 makes the device the source of truth for the session. It also closes the two items F3 left for it: probe-to-track identity (§6 Q1), and latency offsets from the Live API instead of `--offset` (§6 Q2).

Appendix B of `kb/start-feature.md` gives F7 the WebSocket link, not F8: a Node 16.6 client in `companion/src/link/`, a server and snapshot store in `analyzer/src/mixcompanion/session/`, and patch application. It also suggests building the transport handlers and command allowlist here to shorten F8. F7 does both.

**Spec:** the goal, "Touches" and "Done when" of [F7 in `docs/IMPLEMENTATION.md` §3](../../../../docs/IMPLEMENTATION.md#f7-companion-device-session-snapshot), the device contract in §4.3, the "Companion device" row of §5, §6 Q1, Q2 and Q12, and ADR-001, ADR-004 and ADR-007. This file doesn't repeat those. On any conflict, `docs/IMPLEMENTATION.md` wins.

**Usable:** the service holds a live snapshot of your real set, and every probe is mapped to its track with the right latency offset. "The validator checks against your real set" also needs F6's validator, so that half of "Usable" arrives when F6 merges (Decision 12).

## Risk and Complexity Assessment

**Overall Risk:** HIGH

- **Identity is still unproven.** F3 found that Live 11 hides the non-automatable Probe ID parameter. Making it automatable (Decision 2) is the next option, but no one has seen it work. If Live still hides it, or gives a value too imprecise to recover the 20-bit tag, `probe_map` has no plan B in the docs. Phase 3 checks this in Live before the reader is built on it.
- **Max runtime unknowns.** Whether the ES5 bundle loads in Max 8's `[js]` (deferred from F1), how big a JSON message `[js]` can pass to `[node.script]` and at what cost (Decision 8), and how much it costs to observe every visible parameter on a large set (§6 Q12) are all untested. Phase 3 spikes them too.
- **F6 isn't merged.** The MCP `snapshot` tool needs F6's server (Appendix A). F7 builds the store and the tool's output, and wires the tool only if F6 merges first (Decision 12).
- **Time in Live** is shared with F8, F9 and the Windows checks (Appendix A). F7 needs it in two phases.

**Overall Complexity:** HIGH

- F7 touches four parts: the probe (one parameter flag), the `[js]` Live API code, the Node link, and the Python service. It adds two schema bumps, a Max patch, and a Live test set.
- Observing a large set and turning changes into small, correct patches is the hardest piece of code.

## Objectives

1. Meet the F7 "Done when" in §3, except the MCP `snapshot` tool's registration, which waits for F6 (Decision 12).
2. Resolve §6 Q1 (probe-to-track identity) and supply §6 Q2's latency offsets from the Live API.
3. Answer §6 Q12 (snapshot cost) with numbers from a real set.
4. Settle ADR-007's revisit before any device code is written (Decision 1).
5. Shorten F8: the link, the command allowlist and the transport handlers exist and are tested, so F8 only drives them.

## Requirements

### Functional Requirements

- **REQ-1: ADR-007 revisit.** Before any device code, record the decision in `docs/ADR.md` as a dated update to ADR-007 (Decision 1).
- **REQ-2: Schema bumps** (Decision 4), each with fixtures first, then `tools/codegen.sh`:
  - snapshot 0.1.0 → 0.2.0: optional `Device.latency_samples`
  - device-protocol 0.1.0 → 0.2.0: `probe_map` entries carry `probe_tag`, `chain_index` and `latency_offset_samples`, and `probe_instance_id` becomes optional
- **REQ-3: Readable Probe ID.** The probe's Probe ID parameter becomes automatable, so Live 11 lists it on the device and in the Live API (Decision 2). The audio thread and the pass-through don't change, and a host write is still put back.
- **REQ-4: Read-only Live API access.** All `[js]` code reaches Live through one wrapper. The wrapper allows `get` and observation anywhere, and allows `call` and `set` only on a fixed list (Decision 7). Anything else throws, and a test proves it.
- **REQ-5: Full snapshot.** On load, and on `request_snapshot`, the device reads the set into a snapshot that validates against `snapshot.schema.json` 0.2.0 (Decision 6). It sends it as a `snapshot` message, at revision 0 on load and with the request's `correlation_id` when it answers one.
- **REQ-6: Patches.** When tracks, devices, mixer values, sends, routing or visible parameters change, the device sends a `snapshot_patch` (Decision 7). Applying the patch to the previous snapshot gives exactly the snapshot a fresh full read would give. Each patch moves `revision` up by one.
- **REQ-7: Probe map.** The device finds every probe on a track's top-level chain (Decision 3), decodes its tag, and sends `probe_map` with the track, chain index and latency offset (Decision 5). It sends it again when any of those change.
- **REQ-8: Link.** `[js]` and `[node.script]` exchange device-protocol messages as JSON text (Decision 8). The Node half connects to the service over WebSocket on `127.0.0.1`, reconnects with backoff, sends `hello` first, and validates every message against the schemas in both directions (Decision 9).
- **REQ-9: Command allowlist and transport.** The device accepts only `request_snapshot`, `set_loop`, `play`, `stop` and `status`. It answers anything else with `error` `unknown_command`, and a malformed message with `invalid_message`. Each accepted command gets an `ack` or a `live_api_error`. The device sends `transport_state` when play state or the loop changes (Decision 10).
- **REQ-10: Service link and snapshot store** (Decision 11). `mixcompanion.session` has:
  - a WebSocket server for one device
  - a snapshot store that applies patches, checks revisions, and sends `request_snapshot` on a gap or when a patched snapshot fails validation
  - the probe-map join from tags to connected probes' UUIDs and offsets
  - `snapshot_output(detail)`, which gives the MCP tool's `SnapshotOutput` (summary or full)
- **REQ-11: Session CLI.** `mixcompanion session serve [--port N] [--snapshot-out PATH] [--probe-map-out PATH]` runs the service side until stopped, and writes the current snapshot and probe map whenever they change (Decision 11). It's the test harness for Phases 7 and 8 and the way to look at the snapshot before F6.
- **REQ-12: Device patch.** `companion/device/` holds the `.maxpat` source that loads the `[js]` bundle and the `[node.script]` bundle, with a minimal status display. A development `.amxd` is made from it in Max (Decision 13).
- **REQ-13: Live test set.** `tests/live/` has a Live 11 set with known devices (built-in, VST3 and probes, including one probe after a latency-adding device) and its expected snapshot and probe map. A script compares a captured snapshot with the expected file, ignoring session-specific LOM ids (Decision 14).
- **REQ-14: MCP `snapshot`.** If F6's server has merged before Phase 9, register the `snapshot` tool on it with `snapshot_output`. Otherwise defer the registration to F6 (Decision 12).
  - *Updated 2026-12-19:* F6 has merged, so Phase 9 registers the tool. Claude Code is its only client, and it serves snapshots that F6d's investigation tools can use (Decision 18).
- **REQ-15: Assumption checks.** The device and the service check Decision 15's limits, send and record `diagnostic` messages, and `mixcompanion session diagnostics` summarizes them (Decision 15).
- **REQ-16: Locators** *(added 2026-12-19, Dec 18 re-plan)*. The snapshot carries Live's locators (cue points), each with its name and time in beats, so F6d's investigation tools can measure by section. Adding, moving, renaming or removing a locator sends a patch (Decision 17, plan Phase 5b).

### Non-Functional Requirements

- **Read-only.** No code path in the device writes to the Live set other than the three transport actions (ADR-001, ADR-004, `CLAUDE.md`). This is enforced by REQ-4's wrapper and by tests, not only by review.
- **ES5.** `dist/lom/companion.js` passes `npm run check:es5`. `src/lom/` uses no `Map`, `Set`, `Promise` or other post-ES5 runtime features (ADR-007).
- **Node 16.6.** `dist/link/` runs on Node 16.6. Every runtime npm dependency supports Node 16, and a test runs the link bundle under Node 16 (Decision 9).
- **Probe unchanged on the audio thread.** The Probe ID change touches parameter setup only. pluginval and the bit-exact harness test still pass.
- **Snapshot cost (§6 Q12).** The time for a full read and the CPU cost of observing are measured on a large set (at least 32 tracks and 150 devices) and recorded. Target, not a gate: no audible dropouts while observing, and no blocking slice longer than 20 ms. The earlier target of a full read under 2 s was dropped on 2026-12-16: Phase 3 measured about 11 s, so full reads run in slices instead (Decision 7).
- **Patches stay small.** One parameter change gives one `replace` operation, not a rewrite of the track.
- **Types.** Message and snapshot types come from the generated contracts (`companion/src/contracts/`, `mixcompanion.contracts.generated`). No hand-written duplicates.
- Every new dependency has a `THIRD_PARTY.md` row, and `tools/check_third_party.py` passes.
- eslint strict, tsc strict, pyright strict and ruff pass on all new code.

### Testing Requirements

- Level 1 coverage baseline from `kb/leap-settings.md` for both the companion and the analyzer. Every new module has unit tests.
- **Fake LOM trees** (§5): JSON fixtures in `companion/fixtures/` describe sets (an empty set, a small mixed set, a set with groups, returns and sends, plug-ins with exposed parameters, probes before and after latency devices, a duplicated probe). A fake `LiveAPI` reads them under Node, records every `get`, `set`, `call` and observer, and can change a property and fire its observers.
- **Snapshot tests:** the snapshot of each fake tree validates against the schema with Ajv and equals its expected JSON.
- **Patch tests:** for scripted changes to each fake tree (parameter value, mute, rename, add or remove a device, add or remove a track, reorder, routing, send level), applying the emitted patch to the old snapshot gives the fresh snapshot. The same cases, written out as fixtures, pass through the Python store too, so both languages apply patches the same way.
- **Allowlist tests** (§5): every service command outside the list gets `unknown_command`. A full run over each fake tree, including every command, records no `set` or `call` outside REQ-4's list.
- **Probe map tests:** tag decoding from the display string and from the value, the offset sum, probes inside racks ignored, and a duplicated tag reported.
- **Link tests:** the Node client and the Python server talk over a real localhost socket in an integration test: `hello`, full snapshot, patches, a revision gap that triggers `request_snapshot`, an invalid message, reconnect after the server restarts, and every command round trip.
- **Python store tests:** the RFC 6902 Appendix A examples, revision checks, the probe-map join, and `snapshot_output` validated against `snapshot-output.schema.json`.
- **Assumption check tests:** each Decision 15 check fires on a fake tree, or a scripted input, that breaks its limit, and stays quiet on the standard trees. The service records and summarizes them.
- **Probe tests:** Catch2's identity test now expects the parameter to be automatable. The host-write test still passes. pluginval at strictness 5 and the harness host test pass.
- **In Live** (manual, macOS, master muted): Phase 3's spike checks and Phase 8's expected-snapshot comparison.

### Documentation Requirements

- `docs/ADR.md`: a dated ADR-007 update for Decision 1.
- `docs/IMPLEMENTATION.md`: dated F7 updates in §3 (F7's result and what moved to F6), §6 Q1 (resolved or not), Q2 (offsets now automatic), and Q12 (the measured cost).
- `docs/contracts/README.md`: the two version bumps, and that the service, not the device, computes the snapshot hash.
- `companion/README.md`: the `[js]` and `[node.script]` halves, the read-only wrapper, how to build and load the device, and the link port.
- `schemas/probe-protocol/v0/PROTOCOL.md`: the Probe ID parameter is now automatable.
- `tests/live/README.md`: the test set, the smoke checklist and the comparison script.
- Analyzer README: `mixcompanion session serve` and `mixcompanion session diagnostics`.
- `docs/contracts/README.md` also: the `diagnostic` message and its codes.

## Success Criteria

- [ ] On load in Live, the device sends a full snapshot that validates against the snapshot schema.
- [ ] Changing a track, a device or a visible parameter in Live sends a patch, and the service's patched snapshot equals a fresh full read.
- [ ] Each probe in the Live test set maps to its track, with the latency offset the Live API reports.
- [ ] The companion's tests against fake LOM trees pass, including the read-only and allowlist tests.
- [ ] The snapshot of the Live test set matches its expected file.
- [ ] `snapshot_output` returns the summary and full snapshot, validated against the MCP output schema. The MCP tool is registered, or its registration is deferred to F6 and recorded in `docs/IMPLEMENTATION.md`.
- [ ] `tests/contracts/run.sh` and `tools/codegen.sh --check` pass after the schema bumps.
- [ ] Companion build, tests, lint, typecheck and `check:es5`, analyzer pytest, ruff and pyright, the probe's Catch2 tests and pluginval, and `tools/check_third_party.py` pass.
- [ ] Every Decision 15 check fires in a test, and `mixcompanion session diagnostics` summarizes a recorded file.
- [ ] §6 Q12 has measured numbers, and the Decisions below hold or any change is recorded here.
- [ ] The snapshot carries Live's locators, and adding, moving, renaming or removing one sends a patch whose result equals a fresh read (REQ-16).

## Decisions

The developer pre-approved this plan's gates on 2026-12-13 and left open choices to the agent (`kb/start-feature.md` §3 and §4a), then approved every decision below on 2026-12-13.

1. **ADR-007 revisit: stay on `[js]`, keep the TypeScript 5.9 pin.** The developer is still on Live 11 (F3 Phase 4 ran in Live 11.3), and running Live 11 devices in a separate Max 9 is unverified. ADR-007 says to switch to `[v8]` only if either changes, so `src/lom/` stays ES5. The 5.9 pin works today: tsc's ES5 output goes through rollup, typescript-eslint supports 5.9, and `es-check` guards the bundle. Babel or SWC would add a second compiler to fix a problem that hasn't happened yet. Revisit at F12, or sooner if a TypeScript or typescript-eslint update the project needs drops 5.9. *(agent's judgement; approved by the developer on 2026-12-13)*
2. **Probe identity: make Probe ID automatable.** This is F3's "next option" (phase-4-results.md, Identity). The parameter keeps its ID (`probe_id`), name, range (0 to 2²⁰ − 1) and value. Only `withAutomatable(false)` is removed. The probe already puts the value back if a host writes it, so automating it does nothing. Live auto-exposes up to 64 VST3 parameters, and the probe has one, so no Configure Mode is needed. If Phase 3 shows Live still hides it, F7 stops at the Phase 3 decision point and the developer chooses the next step. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Reading the tag:** the device first parses the display string (`str_for_value` of the value), which JUCE writes as the integer. If that doesn't parse, it uses `round(value × (2²⁰ − 1))` when Live gives the parameter a 0 to 1 range, or `round(value)` when Live gives the real range. A 20-bit integer fits exactly in a float32 mantissa, so either way the tag survives. Phase 3 checks which form Live 11 uses.
3. **What counts as a probe:** a plug-in device (VST3 or AU) on a track's top-level chain with a parameter named exactly "Probe ID". The device name is the user's to rename, so it isn't used. Probes inside racks aren't mapped in F7, since v0 snapshots show a rack as one device. The device logs them, and they stay identified by UUID only. *(agent's judgement; approved by the developer on 2026-12-13)*
4. **Schema bumps (fixtures first, then codegen, landed in Phase 1):** *(agent's judgement; approved by the developer on 2026-12-13)*
   - **snapshot 0.2.0:** `Device` gets optional `latency_samples` (integer ≥ 0), the Live API's `latency_in_samples`. It is optional because offline snapshots don't know it (F4 Decision 11). Appendix B anticipated this field.
   - **device-protocol 0.2.0:** each `probe_map` entry gets `probe_tag` (integer, 0 to 2²⁰ − 1), `chain_index` and `latency_offset_samples` (integer ≥ 0). `probe_instance_id` becomes optional, with an `anyOf` that needs either it or `probe_tag`. The device can read only the tag, never the UUID, so it can't fill the field the 0.1.0 schema requires.
   - **Why a minor bump:** relaxing a required field is breaking in general, but no producer of `probe_map` exists yet and every consumer lives in this repo (`docs/contracts/README.md`, Versioning). A `v1/` folder would duplicate seventeen schemas for a message no one has sent. This is recorded as an exception in `docs/contracts/README.md`.
5. **Latency offset:** a probe's offset is the sum of the effective latency of the devices before it on its track (lower `chain_index`). A plain device's effective latency is its `latency_in_samples`. This is the source F3 Decision 5 ranked first and Phase 4 confirmed (480 samples for a 10 ms Lookahead Compressor at 48 kHz). The device observes each device's latency, so changing Lookahead updates the probe map. The service's probe-map join turns tags into `{probe_instance_id: offset}`, the shape F3's `capture(offsets=…)` already takes. Wiring that into the capture loop is F8's job. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Updated 2026-12-14 (Phase 3):** a rack's effective latency is the largest total across its chains, where each chain's total is the sum of its devices' effective latencies, recursing into nested racks. A rack's own `latency_in_samples` isn't used: Live 11 reports 0 for a rack whose chain holds a 441-sample Compressor. Live delays the shorter chains to match, so a probe after the rack hears its track exactly 441 samples late, with both chains on the same sample (`phase-3-results.md`, check 2). The device also observes the latency of devices inside racks, and re-reads a rack when its chains or their devices change. This replaces the earlier assumption that a rack's own value covers its chains. *(agent's judgement from the Phase 3 measurements; approved by the developer on 2026-12-14)*
6. **Snapshot contents and Live API sources:** *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Tracks:** `song.tracks`, then `song.return_tracks`, then `song.master_track`, with `track_ref.index` as the schema describes.
   - **Kind:** `is_foldable` gives `group`, `has_midi_input` gives `midi`, and otherwise `audio`. Returns and master come from their lists.
   - **Group parent:** `group_track` when `is_grouped`.
   - **Routing:** the `display_name` of `output_routing_type` and `output_routing_channel`.
   - **Mixer and sends:** `mixer_device.volume`, `panning` and `sends`. `mute` is `track.mute` and `solo` is `track.solo`. The master track has neither in the Live API, so both are `false`.
   - **Devices:** `track.devices` in order. `device_type` comes from `class_name`: `AuPluginDevice` is `au`, the `MxDevice…` classes are `max_for_live`, and other non-plug-in classes are `builtin`. `PluginDevice` covers both VST2 and VST3, and the Live API doesn't name the format directly. Phase 3 looks for a property that tells them apart. If none does, `PluginDevice` is reported as `vst3`, the developer's format, and the limitation is recorded in the schema description.
   - **Parameters:** every entry of `device.parameters` as the Live API lists it, including "Device On", with `display` from `str_for_value`.
   - **The companion itself** appears on the master track like any Max for Live device.
7. **Observing and patching:** *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Observers:** the device observes the song's track lists and tempo, time signature and loop, and on each track its name, devices list, mute, solo, routing, group membership, each mixer parameter, and each device's parameter list, latency and every parameter's value.
   - **Coalescing:** an observer only marks what changed. A Max `Task` flushes at most every 100 ms. Value changes re-read just those parameters. Structural changes (a track or device added, removed or moved) re-read the affected track, or the whole track list, and re-register its observers.
   - **Patches:** each flush diffs the previous snapshot with the new one and emits only `add`, `remove` and `replace`. Arrays of tracks and devices are diffed by position (a move becomes replaces, which is correct if not minimal). One flush is one patch and one revision.
   - **Read-only wrapper (REQ-4):** `set` is allowed only on `song.loop_start`, `song.loop_length` and `song.loop`. `call` is allowed only for `start_playing`, `stop_playing` and the read-only `str_for_value`, `get_major_version`, `get_minor_version` and `get_bugfix_version`.
   - **Cost fallback:** if Phase 3 finds per-parameter observers too costly on a large set (§6 Q12), parameter values are re-read on a timer for the selected track only, and everywhere else on `request_snapshot`. The developer chooses at the Phase 3 decision point. *(Dropped on 2026-12-16; see the update below.)*
   - **Updated 2026-12-16 (Phase 3): per-parameter observers stay, with three refinements.** On a set with 41 tracks, 174 devices and 5,471 parameters (`phase-3-results.md`, check 7), registering every observer took 12.5 s, releasing them 2.9 s, and a full read about 11 s. 836 callbacks a second during automated playback left Live's CPU meter unchanged at 33–34%. *(agent's recommendation; approved by the developer on 2026-12-16)*
     1. **Slices:** registering and releasing observers and full reads run as `Task` slices of a few milliseconds each, never one blocking loop. Long blocks reach Live's UI: the busy spinner appeared once during the spike's walks.
     2. **Callback values:** a value callback uses the value it carries. The display string comes from `str_for_value` on the observer's own `LiveAPI` object, with no re-pointing. Re-pointing a shared object costs about 0.24 ms by path and about 1 ms by id, against about 0.1 ms for each read. The two callbacks that registration fires (`id`, then the value) count as the first read.
     3. **No timer fallback:** the cost fallback above is dropped. A value-only re-read of every parameter takes about 6 s on that set, and the observers cost nothing measurable.
8. **`[js]` to `[node.script]`:** every device-protocol message crosses as one JSON string in a Max message, both ways. Max dictionaries are lossy for this (booleans become 0 or 1, and single-item arrays can collapse), so they aren't used. Max interns every symbol and never frees it, so each full snapshot leaks its size once. Patches are small, and full snapshots are sent only on load and on request, so the leak should stay small. Phase 3 measures the largest string that crosses and the memory growth over a session. If either is a problem, the fallback is to chunk the JSON. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Updated 2026-12-16 (Phase 3): chunking is required.** A string in a Max message is capped at 32,767 bytes of UTF-8 in both directions, and Max truncates silently (`phase-3-results.md`, check 6). Every device-protocol message crosses as one or more chunks of at most 8,192 UTF-16 code units, under the cap even at 4 bytes a character. Each chunk carries the message id, its index and the chunk count. The receiver reassembles them before parsing and validating, and drops an incomplete message with an `error`. Patches almost always fit in one chunk. The leak measured about 50 MB for 65 MB of distinct strings, roughly one copy per string, which is acceptable at full-snapshot rates. A file handoff (no leak, no cap) stays the alternative if real snapshots are much larger than 1 MB. *(agent's recommendation; approved by the developer on 2026-12-16)*
9. **Link runtime:** the Node half uses `ws` 8 (MIT, supports Node ≥ 10) as the WebSocket client and `ajv` 8 with `ajv-formats` (MIT) for runtime validation (F2 left runtime validation in `src/link/` for F7). Rollup bundles `src/link/` with these dependencies and the schemas into one CommonJS file, `dist/link/link.js`, so the device needs no `npm install` in Max. A test runs the bundle under Node 16 when available locally, and the link's unit tests run on the build's Node 22. *(agent's judgement; approved by the developer on 2026-12-13)*
10. **Commands and transport:** both halves enforce the allowlist. The Node half rejects anything that fails the `service-message` schema, and the `[js]` dispatcher rejects any type it doesn't handle. `set_loop` sets `loop_start` and `loop_length` and switches the loop on. `play` and `stop` call `start_playing` and `stop_playing`. `status` shows the text on the device. `transport_state` is sent when `is_playing` or the loop changes, with the song time at that moment, not on every song-time tick. In-Live checks of play, stop and set loop come with F8, though Phase 8 runs them once. *(agent's judgement; approved by the developer on 2026-12-13)*
11. **Service side:** *(agent's judgement; approved by the developer on 2026-12-13)*
    - **Server:** `websockets` (BSD-3-Clause) on `127.0.0.1`, port 47801 by default (the probes use 47800). One device at a time, and a new connection replaces the old one, since reloading a device reconnects before the old socket times out.
    - **Patches:** applied by the analyzer's own RFC 6902 code (all six operations, about 100 lines), not a library, to keep the bundled runtime small for F12. A patch whose `base_revision` doesn't match, or whose result fails schema validation, triggers `request_snapshot`.
    - **Hash:** the service hashes the snapshot with F4's `snapshot_hash`. The device doesn't hash.
    - **CLI:** `mixcompanion session serve` lives in the existing `mixcompanion` script (F4 Decision 14). F6's daemon will host the same server and store.
12. **MCP `snapshot` waits for F6.** The tool needs F6's server, which isn't merged (Appendix A). F7 provides `SnapshotStore.snapshot_output(detail)`, which builds the `SnapshotOutput` model and is tested against `snapshot-output.schema.json`, so the tool is a few lines for F6. If F6 merges before Phase 9, Phase 9 registers the tool. Otherwise the registration and the "Usable: the validator checks against your real set" check move to F6, recorded in `docs/IMPLEMENTATION.md` §3. *(agent's judgement; approved by the developer on 2026-12-13)*
    - *Updated 2026-12-19:* F6 merged to main on 2026-12-17, so Phase 9 registers the tool. Decision 18 says what it serves.
13. **Device build:** the `.maxpat` source is committed. A development `.amxd` is made by opening it in Max and saving it as a device, following `companion/README.md`, and loads the bundles from `companion/dist/`. Scripting the `.amxd` build and freezing it are F12. *(agent's judgement; approved by the developer on 2026-12-13)*
14. **Expected-snapshot comparison:** `tools/compare_snapshot.py ACTUAL EXPECTED` replaces every `lom_id` with a placeholder (LOM ids don't survive a reload, §4.3), compares numbers within 1e-6 and everything else exactly, and prints a path-by-path diff. The `.als` test set is the developer's own and contains no third-party audio. *(agent's judgement; approved by the developer on 2026-12-13)*
15. **Assumption checks (added 2026-12-16, after Phase 3):** Phase 3 changed two decisions and left several limits that only real sets will test. Code that relies on one of those limits checks it. When a check fails, the product carries on and records a diagnostic. *(proposed by the developer, designed by the agent; approved by the developer on 2026-12-16)*
   - **Message:** device-protocol gets a `diagnostic` message: `code` (such as `D8.snapshot_large`), `decision` (the decision it guards), `severity` (`info` or `warn`), `observed`, `limit`, an optional `detail`, and `count`, `first_seen` and `last_seen`. The device sends a code the first time it fires, then at most once a minute with the updated count. It goes into device-protocol 0.2.0, which hasn't left this branch, so no further bump.
   - **Service:** the service records the device's diagnostics and its own in `diagnostics.jsonl` (`mixcompanion session serve --diagnostics-out PATH`). `mixcompanion session diagnostics PATH` prints one line per code. Nothing leaves the machine.
   - **Checks.** Each one lands in the phase that builds the code it guards, with a test that makes it fire:

     | Phase | Code | Fires when |
     | --- | --- | --- |
     | 4 | `D5.rack_reports_latency` | a rack's own `latency_in_samples` isn't 0 (Live's behavior changed) |
     | 4 | `D6.unknown_class` | a `class_name` outside the known built-in, plug-in and Max for Live classes |
     | 4 | `D6.routing_shape` | routing JSON isn't wrapped as `{"<property>": {"display_name": …}}` |
     | 4 | `D6.untested_version` (info) | Live or Max isn't 11.3.43 or 8.5.8, the Phase 3 versions |
     | 4 | `D8.snapshot_large` | a full snapshot is over 1 MB of JSON |
     | 4 | `D7.full_read_slow` | a full read takes longer than 20 s from start to end |
     | 5 | `D2.tag_fallback` | Probe ID's display string doesn't parse, so the value is used |
     | 5 | `D7.callback_rate` | more than 1,000 callbacks a second, sustained for 10 s |
     | 5 | `D7.flush_slow` | a flush takes more than 50 ms |
     | 6 | `D2.tag_unmatched` | a probe-map tag matches no connected probe, or two probes share a tag |
     | 6 | `D7.patch_rejected` | a patch is rejected for its revision or its result, so a full snapshot is requested |
     | 7 | `D8.chunk_incomplete` | a chunked message doesn't complete |
     | 7 | `D8.bytes_crossed` | more than 50 MB of strings have crossed `[js]` and `[node.script]` in a session (the leak estimate) |

   - **Passed on:** F8 compares each probe's measured offset with its predicted one (`D5.offset_mismatch`), the strongest check of Decision 5.

16. **Parked partway through Phase 5 (added 2026-12-19).** The Dec 18 re-plan (`docs/IMPLEMENTATION.md` §3, ADR-008) orders the features F6b → F6c → F6d → F7, because advice quality is now the riskiest unknown. F7 stops here and resumes on this branch after F6d, with this plan as written plus Decisions 17 and 18 and plan Phase 5b. `main` (F5, F6, F9 and the re-plan) was merged into this branch on 2026-12-19, with contracts, companion and analyzer checks passing. *(requested by the developer on 2026-12-19)*
    - **Done:** Phases 1, 3 and 4, and Phase 2 apart from its CI box. Phase 5's four TDD cycles are committed: 5a, the diff; 5b, the probe map; 5c, value observers and the flush; 5d, structural changes (`89b05d2` RED, `ead764a` GREEN). They include every plan patch case, with fixtures in `companion/fixtures/patches/`.
    - **Left in Phase 5:** the developer's review of the 5d GREEN, then ticking Phase 5's four success criteria.
    - **Left after Phase 5:** Phase 2's second box, once CI's AU pluginval passes on the pushed branch; Phase 5b (locators); and Phases 6–9.
17. **Locators (added 2026-12-19, Dec 18 re-plan).** F6d's investigation tools measure by section, and a locator is how the developer names one in Live ("Chorus 1"). *(requested by the developer on 2026-12-19; the shape is the agent's judgement, to confirm when F7 resumes)*
    - **Shape:** the snapshot's `set` gets an optional `locators` array, sorted by time. Each entry has `name` and `time_beats`. A locator marks a point, not a range, so a section runs from one locator to the next, or to the loop end. Offline snapshots leave the field out.
    - **Source:** `song.cue_points`, with each `CuePoint`'s `name` and `time` (in beats). Beats become seconds through the set's tempo, which the developer keeps constant.
    - **Observing:** the device observes `cue_points` and each cue point's `name` and `time`, in the set's scope. Any change to them re-reads the locators and patches `/set/locators`. Reading cue points is a `get`, and `CuePoint.jump` stays outside REQ-4's call list.
    - **Schema:** goes into snapshot 0.2.0 if that version still hasn't left this branch when F7 resumes. Otherwise it's a minor bump, 0.3.0. Fixtures come first, then codegen.
    - **Phase:** a new Phase 5b, after the observers it builds on and before Phase 6, so the Python store and `snapshot_output` see locators from the start.
18. **Claude Code is the only client, and `snapshot` serves F6d (added 2026-12-19, Dec 18 re-plan).** The re-plan makes the product a personal tool used from Claude Code only, so no other MCP client is designed for or tested. Phase 9 registers `snapshot` on F6's server (Decision 12's update) and shapes it for F6d's investigation tools. *(requested by the developer on 2026-12-19)*
    - **Both details** carry the tempo, time signature, loop and locators, so the model can turn "the chorus" into the `section` a tool call takes.
    - **Track refs:** the snapshot's track names and refs are the ones F6d's tools take. Phase 9 checks them against F6d's capture folder layout (one WAV per track, plus the snapshot), so a tool call and the snapshot name the same tracks.
    - **The full detail** is the snapshot as stored, within F6d's tool result budget (§6 Q21). If a large set exceeds the budget, the summary stays the default.

## Open Questions

None that block starting. These are answered during the feature:

- **Does an automatable Probe ID show in Live 11, and in which form?** Phase 3. If not, F7 pauses at the Phase 3 decision point (Decision 2).
- **§6 Q12, snapshot cost.** Measured in Phase 3, which may change Decision 7.
- **Passed on:** §6 Q3 (fader and pan in relations) stays with F5 and F8. §6 Q13 (plug-in parameter ranges in the validator) stays with F6. The snapshot carries the raw min, max and display string F6 needs.

## Dependencies

- **F2 (hard, merged):** the snapshot, device-protocol and MCP schemas and their generated types.
- **F3 (merged):** the probe, its tag, the `capture(offsets=…)` input, and the Phase 4 identity and latency results that Decisions 2 and 5 build on.
- **F4 (merged):** `snapshot_hash` and the offline snapshot convention, which the store and the comparison reuse.
- **F6 (merged to main on 2026-12-17, and into this branch on 2026-12-19):** the MCP server for the `snapshot` tool (Decisions 12 and 18).
- **F6d (before F7 resumes):** the investigation tools, their `section` input and the capture folder layout that the `snapshot` tool serves (Decisions 16 to 18).
- **F8 (later):** drives the link and transport to capture, and moves the capture loop into the library. F7 builds what F8 calls.

## Constraints

- Hard rules in `CLAUDE.md`: the product never writes to the Live set, the device rejects any command outside §4.3, `[js]` code compiles to ES5, the probe's audio thread does no allocation, locks or I/O and passes audio bit-exact, and generated code isn't hand-edited.
- `leap/` is a submodule and isn't edited.
- **Time in Live:** Phase 3 (spike) and Phase 8 (test set) need the developer in Live 11 on macOS. Every other phase runs offline.

## Assumptions

- `DeviceParameter.value`, `Device.latency_in_samples`, `Track.devices` and the mixer and routing properties are observable in Live 11's Live API, as the LOM documentation lists them. Phase 3 checks the ones the docs mark unclear (`latency_in_samples`, routing).
- Max 8.5's `[js]` provides `JSON`, `LiveAPI`, `Task` and `outlet`, and the `[js]` bundle from F1 loads unchanged.
- The developer's sets use constant tempo, so transport state needs no tempo-map handling.

## Out of Scope

- `listen`, the capture loop driven from the service, and bar-based sections (F8).
- Using the probe map inside capture (F8). F7 delivers the join.
- Rack inner chains in the snapshot, and probes inside racks.
- The MCP server itself and the validator (F6).
- AU identity in Live (F12) and Windows in Live (before F12, F3 Decision 9).
- A frozen `.amxd`, signing and installers (F12).
- Any write to the Live set beyond play, stop and set loop.
