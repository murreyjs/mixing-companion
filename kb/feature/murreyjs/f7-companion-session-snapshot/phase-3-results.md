# F7 Phase 3 Results: Spike in Live

**Author:** Joseph Murrey<br>
**Date Started:** 2026-12-14<br>
**Status:** completed

---

## Setup

- **Host:** Live 11 Suite on macOS, with its bundled Max 8. Versions: see check 5.
- **Probe:** 0.1.1 VST3 from Phase 2 (automatable Probe ID).
- **Spike:** `tests/live/spikes/` (see its README). Results come from `tests/live/spikes/out/spike.log`.
- **Small set:** two tracks with MC Probe, one after a Compressor with 10 ms Lookahead; a Compressor inside an Audio Effect Rack, followed by a probe; a VST2 and a VST3 plug-in; a return with sends; a group; a MIDI track.
- **Large set:** pending (check 7).

## 1. Identity (Decision 2)

**PASS.** Probe ID shows without Configure Mode and is in `device.parameters` (index 1, after Device On). Live gives it a 0 to 1 range, and `str_for_value` returns the integer tag.

| Track | Chain index | `value` | `min`, `max` | `is_quantized` | `str_for_value` | Decoded tag | Handshake `probe_tag` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 0 | 0.5382266640663147 | 0, 1 | 0 | `564371` | 564371 | 564371 |
| B (after a Compressor) | 1 | 0.22348710894584656 | 0, 1 | 0 | `234343` | 234343 | 234343 |
| C (after a rack) | 1 | 0.9843149185180664 | 0, 1 | 0 | `1032128` | 1032128 | 1032128 |

- **Decoding:** the display string parses on all three. The fallback `round(value × (2²⁰ − 1))` gives the same tags, and `round(value)` would be wrong, so Decision 2's order holds.
- **Handshake:** `uv run mixcompanion-capture --out ../captures/f7-p3 --probes 3 --seconds 2` at 44.1 kHz. A first attempt failed with `too_short` because playback stopped after 0.37 s.
- **Other fields:** `original_name` is "Probe ID", `state` 0 and `automation_state` 0.
- **Plug-ins without a probe:** both FabFilter Pro-Q 3 instances report one parameter (Device On) until their parameters are configured.

## 2. Latency (Decision 5)

Observing latency passes. The rack assumption fails, so Decision 5 is changed (approved 2026-12-14).

| Device | `latency_in_samples` (44.1 kHz) |
| --- | --- |
| Track B: Compressor, Lookahead 10 ms | 441 |
| Track C: Audio Effect Rack holding that Compressor | **0** |
| Track C: the Compressor inside the rack | 441 |
| MC Probe, Pro-Q 3, EQ Eight, Delay, Convolution Reverb Pro | 0 |
| The spike Max for Live device on the master | 4096 |

- **Observing:** `latency_in_samples` is observable on top-level devices and on devices inside rack chains. Lookahead 10 → 1 → 10 ms fired 441 → 44 → 441 on both Compressors. The rack's own value stayed 0 throughout.
- **Registration callbacks:** setting `property` fires `["id", n]` and then the current value straight away. The device must ignore these, or treat them as the first read.
- **The rack doesn't report its chains:** Decision 5 assumed the rack's own `latency_in_samples` covers its chains. It doesn't.
- **Audio test of the rack (`captures/f7-p3-rack`):** the click clip (`click-44k.wav`, Warp off) on tracks A and C. C's rack has two chains: the Compressor (Lookahead 10 ms, Threshold 0 dB) and an empty chain. Raw capture, no `--offset`:
  - A's clicks are at 22050, 44100, 66150 and so on, at level 0.5 (both channels summed).
  - C's clicks are at 22491, 44541, 66591 and so on: exactly +441, one click each time, at level 1.0.
  - `measure_alignment.py` reports C against A at +441.0.
  - The doubled level shows both chains arriving on the same sample. Live delays the shorter chain to match the longer one, so a rack's effective latency is its longest chain's total.
- **The spike device's 4096 samples:** only while its Max editor was open. With the editor closed it reports 0, so a companion device on the master adds no latency in normal use.
- **`[node.script]` restarts:** each time the device is saved, since saving reloads it. Expected.

## 3. Plug-in Format (Decision 6)

**No property tells VST2 from VST3.** Both formats are `PluginDevice` with `type` 2, and `info` lists the same properties for both: `can_have_chains`, `can_have_drum_pads`, `class_display_name`, `class_name`, `is_active`, `latency_in_ms`, `latency_in_samples`, `name`, `presets`, `selected_preset_index` and `type`, plus the function `store_chosen_bank`.

| Device | `class_display_name` | Parameters | `presets` |
| --- | --- | --- | --- |
| Track D, device 0: FabFilter Pro-Q 3 | FabFilter Pro-Q 3 | 1 (Device On only, not configured) | `["Default Setting"]` |
| Track D, device 1: FabFilter Pro-Q 3 | FabFilter Pro-Q 3 | 1 | `["Default"]` |
| MC Probe (VST3) | MC Probe | 2 | `["Default"]` |

- **`presets`:** the two Pro-Q 3 instances differ only here, and that's the plug-in's own program name, not a format marker. It isn't used.
- **Outcome:** Decision 6's fallback applies as written. `PluginDevice` is reported as `vst3`, and the schema description records the limitation. `AuPluginDevice` stays `au`. No change to approve.
- **Also:** `latency_in_ms` exists alongside `latency_in_samples`.

## 4. Routing and Mixer (Decision 6)

**PASS: Decision 6's sources hold.** The reader needs one parsing detail, below.

- **Routing values:** `get("output_routing_type")` returns one JSON string wrapped in the property's name: `{"output_routing_type": {"display_name": "Master", "identifier": 0}}`, and the same for `output_routing_channel`. The reader parses it and reads `[name].display_name`. The spike read the top level, so it logged "undefined".

| Track | Kind fields | Output type | Output channel | Sends |
| --- | --- | --- | --- | --- |
| A, B, C (audio) | `has_audio_input` 1 | Master | `""` | A −14.0 dB; B −46.0 and −11.2 dB; C −10.6 dB |
| 4-Group | `is_foldable` 1, `can_be_armed` 0 | Master | `""` | −inf |
| D (audio, in the group) | `is_grouped` 1, `group_track` id 185 | 4-Group | `""` | −inf |
| E (MIDI, in the group, no instrument) | `has_midi_input` 1, `has_audio_output` 0, `group_track` id 185 | No Output | `""` | −inf |
| Returns A and B | `can_be_armed` 0 | Master | `""` | 2 each, at −inf (return-to-return, disabled by default) |
| Master | | none | none | 0 |

- **Master:** `get` for `output_routing_type`, `output_routing_channel`, `mute`, `solo` and `muted_via_solo` returns a bare `0` instead of a value list, so the master doesn't have them. As Decision 6 says, mute and solo are `false`. Routing is left empty.
- **Mixer:** `volume` and `panning` read with `str_for_value` (`0.0 dB`, `C`). Volume is 0 to 1 (0.85 is 0.0 dB), panning −1 to 1. Each send is named after its return, in return order, so a send's index is its return's index.
- **Group parent:** `group_track` gives an id. The reader maps it to the group's `track_ref.index` from its own track list.

## 5. `[js]` Bundle and Environment

**PASS.** `[js companion.js]` (F1's `dist/lom/companion.js`) loads and prints `mixcompanion lom 0.1.0` in the Max console.

- **Versions:** Live 11.3.43, Max 8.5.8 (`max.version` 858), Node v16.6.0 in `[node.script]`. These match the companion README.
- **Machine:** Intel Core i7 Mac. `max.arch` is `x64`, and Live runs natively (no Rosetta).
- **Globals:** `JSON`, `Task`, `LiveAPI`, `Dict`, `Date.now`, `Array.isArray`, `Object.keys` and `Array.prototype.forEach` are all present.

### Setup Notes

- **Probe signing:** the 0.1.1 VST3 copied from `probe/build/` didn't appear in Live. Its ad-hoc signature fails `codesign --verify` ("a sealed resource is missing or invalid") because the build writes `Resources/moduleinfo.json` after signing. Live's scanner skipped it without logging anything. Re-signing the installed copy with `codesign --force --deep -s -` fixed it. Follow-up: the probe build should sign after `moduleinfo.json` is written.
- **`build` run three times:** the patch got three `[node.script]` boxes, so every log line arrived three times. The extras were deleted before the checks.

## 6. Message Size (Decision 8)

**FAIL for single strings: a Max message carries at most 32,767 bytes of UTF-8, in both directions, and anything longer is truncated without an error.** Decision 8 now requires chunking (approved 2026-12-16).

The payload is JSON with a padding string of quotes, backslashes, commas, semicolons, braces, `$1`, `#0`, a tab, and Latin, CJK and emoji characters.

| Test | Result |
| --- | --- |
| `sizes` 10 KB (11,515 characters, 13,045 bytes), `[js]` to Node and back | Intact, every character preserved. 101 ms the first time, 13 ms the second |
| `sizes` 100 KB and 1 MB, `[js]` to Node | Node got 28,897 characters, exactly 32,767 bytes. Truncated |
| `nodegen 1000 1`: 1 MB (1,228,849 bytes) from Node to `[js]` | `[js]` got 28,681 characters. Truncated |
| `soak 1000 30`, `[js]` to Node and back | 1,000 round trips, each cut to 32,767 bytes (30 KB of this text is over the cap). Mean 3.0 ms, max 22 ms, 4.6 s in total |

- **Memory:** Live went from 1.29 GB to 1.34 GB in Activity Monitor across `nodegen` and the soak, about 65 MB of distinct strings (32 MB each way). That's roughly one copy kept per string, as expected from Max interning symbols for good.
- **Speed:** about 3 ms for a 32 KB round trip, so roughly 10 MB/s. Not a constraint.
- **Spike bug:** `build` set multi-word message boxes as one symbol (`soak 100 100`), so the first soak clicks logged `unknown message`. `spike.js` now splits them.
- **`[node.script]`** restarted 17 times while the device was edited and saved. Each save reloads it.

## 7. Cost (§6 Q12, Decision 7)

**PASS for per-parameter observers. FAIL for timer re-reads and for blocking loops.** Decision 7 holds, with three refinements, listed under Decisions.

- **Set:** the small set plus 32 copies of one audio track: a looping click clip; EQ Eight, Compressor, Saturator, Auto Filter and Utility; and arrangement automation on Auto Filter Frequency and Utility Gain. 41 tracks (38 plus 2 returns and the master), 174 devices, 5,471 parameters, at 85 BPM with the transport loop on and the master volume down.

### Full Read (`walk`)

| Pass | Time | Per parameter |
| --- | --- | --- |
| List every parameter's path | 112–160 ms | |
| Full read by path: name, value, min, max, `is_quantized` and `str_for_value`, re-pointing the shared object's path for each read | 10.7–12.1 s (seven runs back to back) | 1.95–2.21 ms |
| Resolve each path to its id | 1.3 s | 0.24 ms |
| Full read by id: one `id` re-point, then six reads | 9.0 s | 1.64 ms |
| Value and `str_for_value` by id | 6.9 s | 1.25 ms |
| Value only by id | 6.0 s | 1.10 ms |

- **Costs per operation:** re-pointing by `id` costs about 1 ms, re-pointing by `path` about 0.24 ms, and each `get` or `call` after that about 0.1 ms.
- **The seven runs:** the first was clicked several times by accident. `[js]` handles one message at a time, so they queued and ran one after another, each timing only itself. They agree within about 10%.
- **Responsiveness:** across about 80 s of walks back to back, Live didn't visibly freeze. The macOS busy spinner appeared once, briefly. A full read blocks Max's thread, and long blocks reach Live's UI. That's why the reader slices its work.

### Observers (`observe_all`)

| Measure | Result |
| --- | --- |
| Register a value observer on every parameter | 5,471 in 12.5 s (2.3 ms each), with 10,942 callbacks during registration (`id`, then the value, for each) |
| Callbacks during 70 s of playback | 58,450, or 836 a second, from 64 automated parameters: about 13 a second each |
| Release them all | 2.9 s |
| Live's CPU meter, 60 s of playback | 33–35% without observers, 33–34% with them. No dropouts heard |

- **What the CPU meter shows:** the audio engine's load. `[js]` runs on Max's thread, so the meter shows observers don't affect audio. It doesn't measure how busy Max's thread was.

### Snapshot Size Estimate

At about 120 bytes of JSON for each parameter, a full snapshot of this set is about 650 KB: roughly 80 chunks under Decision 8.

## Decisions

- **Decision 2 (identity):** confirmed. Live lists the automatable Probe ID, and the display string decodes to the handshake tag on all three probes.
- **Decision 5 (latency):** changed and approved on 2026-12-14. A rack's latency is its longest chain's total, not its own `latency_in_samples`.
- **Decision 6 (sources):** confirmed. `PluginDevice` is reported as `vst3`, since no property tells VST2 from VST3. Routing values are read from `[name].display_name`. The master has no routing, mute or solo.
- **Decision 7 (observers):** confirmed for per-parameter observers, with refinements approved on 2026-12-16:
  1. Registering, releasing and full reads run in `Task` slices, never one blocking loop.
  2. A value callback uses the value it carries. The display string comes from `str_for_value` on the observer's own object, with no re-pointing.
  3. The cost fallback (a timer re-read outside the selected track) is dropped. One pass takes 6 s on this set.
- **Decision 8 (transport):** changed and approved on 2026-12-16. Chunks of at most 8,192 UTF-16 code units.
- **Decision 15 (assumption checks):** added and approved on 2026-12-16, at the developer's suggestion. The limits found here are checked in real use and recorded as local diagnostics.
- **Follow-up:** the probe build signs before it writes `moduleinfo.json`, so the bundle it produces fails `codesign --verify` (Setup Notes, check 5).
