# F7 Phase 3 Results: Spike in Live

**Author:** Joseph Murrey<br>
**Date Started:** 2026-12-14<br>
**Status:** in progress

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
- **The spike device's 4096 samples:** upstream probes aren't affected. To check with the Max editor closed: if the companion on the master adds 4096 samples (93 ms at 44.1 kHz) to the set, that matters for the Phase 8 device.
- **`[node.script]` restarted** during the run (a new pid at the end of the log). Cause to confirm (a device save reloads it).

## 3. Plug-in Format (Decision 6)

Pending.

## 4. Routing and Mixer (Decision 6)

Pending.

## 5. `[js]` Bundle and Environment

**PASS.** `[js companion.js]` (F1's `dist/lom/companion.js`) loads and prints `mixcompanion lom 0.1.0` in the Max console.

- **Versions:** Live 11.3.43, Max 8.5.8 (`max.version` 858), Node v16.6.0 in `[node.script]`. These match the companion README.
- **Machine:** Intel Core i7 Mac. `max.arch` is `x64`, and Live runs natively (no Rosetta).
- **Globals:** `JSON`, `Task`, `LiveAPI`, `Dict`, `Date.now`, `Array.isArray`, `Object.keys` and `Array.prototype.forEach` are all present.

### Setup Notes

- **Probe signing:** the 0.1.1 VST3 copied from `probe/build/` didn't appear in Live. Its ad-hoc signature fails `codesign --verify` ("a sealed resource is missing or invalid") because the build writes `Resources/moduleinfo.json` after signing. Live's scanner skipped it without logging anything. Re-signing the installed copy with `codesign --force --deep -s -` fixed it. Follow-up: the probe build should sign after `moduleinfo.json` is written.
- **`build` run three times:** the patch got three `[node.script]` boxes, so every log line arrived three times. The extras were deleted before the checks.

## 6. Message Size (Decision 8)

Pending.

## 7. Cost (§6 Q12, Decision 7)

Pending.

## Decisions

Pending: one line for each of Decisions 2, 5, 6, 7 and 8, confirmed or changed with the developer's approval.
