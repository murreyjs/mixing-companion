# F3 Phase 4 Results: In-Live Spike

**Author:** Joseph Murrey<br>
**Date Started:** 2026-12-10<br>
**Status:** completed, awaiting review

---

## Setup

- **Host:** Live 11 Suite on macOS, with its bundled Max 8.
- **Live version:** 11.3.43.
- **Audio interface and driver:** MacBook Pro Speakers (Core Audio), switched between 48 and 44.1 kHz in Live's preferences.
- **Test set:** built from the steps in `probe/README.md` (Click test set).
- **Delay Compensation:** on.
- **Probe tags:** read from `capture.json`, since Live doesn't show the Probe ID parameter (see Identity). Plain tracks: A `959460` and B `477402`. Track C (Compressor, Lookahead 10 ms): `485309`, picked out by its offset.
- **Compressor:** sidechain EQ off, Threshold 0 dB.

Each run follows the same steps:

1. The developer sets Live up for the run and starts playback.
2. The agent runs `uv run mixcompanion-capture --out ../captures/<run>` from `analyzer/`.
3. The agent runs `measure_alignment.py` for the pairs A–B, A–C and B–C.
4. The agent records the offsets, the verdicts and the sidecar's drops and gaps below.

A positive offset means probe B is late against probe A. The tolerance is ±1 sample (Decision 6).

## Click Alignment Runs

| Run | Rate | Buffer | Condition | A–B | A–C | B–C | Drops/gaps | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| r1 | 48 kHz | 64 | steady 120 BPM | +0.0 | +480.0 | +480.0 | 0/0/0 | A–B PASS; C late by 480 (uncompensated) |
| r2 | 48 kHz | 256 | steady 120 BPM, `--offset C=480` | +0.0 | +0.0 | +0.0 | 0/0/0 | PASS |
| r3 | 48 kHz | 1024 | steady 120 BPM, `--offset C=480` | +0.0 | +0.0 | +0.0 | 0/0/0 | PASS |
| r4 | 44.1 kHz | 256 | steady 120 BPM, no offset | +0.0 | +441.0 | +441.0 | 0/0/0 | A–B PASS; C late by 441 (10 ms at 44.1 kHz) |
| r5 | 48 kHz | 256 | tempo automation inside the loop (120 to 90 BPM), `--offset C=480` | +0.0 | +0.0 | +0.0 | 0/32/0 | Alignment PASS; capture broken by play-head jumps (see Observations) |
| r5 rerun | 48 kHz | 256 | after the fix (`195bce9`): 120 down to 90 BPM, then flat; `--offset C=480` | +0.0 | +0.0 | +0.0 | 0/0/0 | PASS. Pass 475,450 samples; clicks exactly 24,000 apart in every WAV |
| r5b | 48 kHz | 256 | after the fix: 120 down to 90 BPM at bar 3, back up to 120 at bar 5; `--offset C=480` | +0.0 | +0.0 | +0.0 | 0/0/0 | PASS. Pass 441,909 samples before trimming (about 441,900 expected); clicks exactly 24,000 apart |
| r6 | 48 kHz | 256 then 512 | r6a at 256 with Live playing; buffer changed to 512 without stopping; r6b captured; `--offset C=480` | +0.0, +0.0 | +0.0, +0.0 | +0.0, +0.0 | 0/0/0 both | PASS. Probes kept their UUIDs across the change |

The A–C and B–C columns are the latency track against the plain tracks.

## Latency Compensation (Decision 5)

- **Expected device latency:** 10 ms Lookahead. The LOM reports the Compressor's `latency_in_samples` as **480** at 48 kHz.
- **Measured offset of C:** +480.0 samples at 48 kHz (r1) and +441.0 at 44.1 kHz (r4), with no offset applied. With `--offset C=480`, r2, r3, r5, r5b and r6 are all +0.0.
- **Finding:** Live 11 does **not** shift the play head for latency upstream of the probe. Delay Compensation lines the tracks up after the device chain, so a probe hears its track late by the sum of the latencies before it.
- **Offset source:** the Live API. A throwaway `live.object` patch read `latency_in_samples` 480 on the Compressor and 0 on MC Probe. F7's companion device can sum the device latencies before each probe on its track and send them as offsets. That is source 1 in Decision 5, so no calibration impulse is needed. Until F7, `--offset` covers the manual case.

## Identity (Decision 3, REQ-5)

The check, for each format:

1. Load the format on a track, without Configure Mode.
2. Check that "Probe ID" appears in the device's parameter list.
3. Read its value with a throwaway Max for Live patch: `live.path live_set tracks <n> devices <m>`, then `live.object`, `get parameters`, then `get name` and `get value` on each parameter.
4. Compare the value with the `probe_tag` in `capture.json`.

| Format | Shown without Configure Mode | Read through the LOM | Value matches `probe_tag` | Fallback used |
| --- | --- | --- | --- | --- |
| VST3 | No. The device panel only offers Configure, which needs a plug-in window, and the probe has none. | No. `get parameters` returns a single id (130), presumably Live's own Device On. | — | None worked; see below |
| AU | Deferred | Deferred | Deferred | — |

- **VST3 finding:** Live 11 leaves the non-automatable Probe ID parameter out of both the device panel and the LOM. The Decision 3 fallbacks don't help: there's no parameter whose display string could carry the tag, and the LOM `name` is the plug-in's name ("MC Probe"), which is the same for every instance.
- **Next option (not part of Phase 4):** make Probe ID automatable. Live should then list it, and the probe already resets the value if a host writes to it. Following the plan's decision point, identity becomes a §6 Q1 follow-up owned by F7 unless it's picked up earlier.
- **AU: deferred on 2026-12-12.** macOS didn't register the component, so Live's AU scan never saw it. That held in both the user and the system Components folders, and before and after ad-hoc signing. Other user-folder AUs were missing from `auval -a` too, while `auval -v aufx Mcpb Mxcp` passes. The developer uses VST3, and distribution isn't a concern yet, so the AU check waits for F12.

## Bandwidth (NFR)

- **Setup:** 8 stereo tracks, each playing the click with an MC Probe, at 48 kHz and a 128-sample buffer.
- **Capture:** `--seconds 60` with the loop off, and `--probes 8`.

| Probes | Rate | Buffer | Length | Dropped frames | Sequence gaps | Gaps | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | 48 kHz | 128 | 60 s (2,880,000 samples) | 0 on all 8 | 0 on all 8 | 0 on all 8 | PASS, about 3.1 MB/s of float audio |

## Observations

- **Duplicated probe:** track C was made by duplicating track A, so its probe connected with A's UUID. The receiver sent `reassign_id`, and the probe took a new UUID. Decision 3's duplicate handling works in Live.
- **The sample position follows the tempo, not elapsed time (r5).** Live 11 reports each block's `time_in_samples` as `ppq_position × rate × 60 / tempo`, using the *current* tempo. A header dump during r5 matched that formula on every block.
  - Live steps tempo automation about every quarter beat. At each step, the sample position jumps forward by up to 2,647 samples at 48 kHz, while the audio itself has no break.
  - The loop at 90 BPM reports 512,000 samples (16 beats at 90 BPM), but the real pass is about 476,900 samples.
  - Every probe gets the same values, so probes still line up with each other. But the aligner reads each jump as a gap and fills it with silence: r5 had 32 gaps and 36,070 inserted samples per probe.
  - At a steady tempo, the sample position advances exactly by the block size, so r1–r4 aren't affected.
  - **Consequence:** Decision 7's "sample positions don't depend on tempo" doesn't hold in Live 11. The aligner can't treat `time_in_samples` as a continuous timeline when the tempo changes.
  - **Fix:** Decision 7 was updated on 2026-12-11. The aligner now places blocks end to end and finds wraps from `ppq_position` (TDD: `bdb2501` RED, `195bce9` GREEN). The r5 rerun and r5b, which ramps the tempo up as well as down, have no gaps and keep every click exactly 0.5 s apart.

## Decision

**Go.** Every run is within ±1 sample (all are +0.0) once track C has its latency offset, at 64, 256, 512 and 1024 samples, 44.1 and 48 kHz, through tempo ramps both ways and a buffer change while playing. The offset is exactly the upstream device latency, and the Live API reports that latency, so no wider tolerance or `plugin~` fallback is needed.

Carried forward:

- **Identity:** Live hides the non-automatable Probe ID. Making it automatable is the next option. Following the decision point, this is a §6 Q1 follow-up for F7, not a capture blocker.
- **AU:** the in-Live AU checks are deferred to F12.
- **`--seconds` under tempo changes:** the CLI still uses Live's sample positions to decide when N seconds have passed, so under tempo automation it can stop a little early or late. That's an edge case, since the developer works at a constant tempo.
