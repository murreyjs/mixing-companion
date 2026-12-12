# F3 Phase 4 Results: In-Live Spike

**Author:** Joseph Murrey<br>
**Date Started:** 2026-12-10<br>
**Status:** in-progress

---

## Setup

- **Host:** Live 11 Suite on macOS, with its bundled Max 8.
- **Live version:** _to record_.
- **Audio interface and driver:** _to record_.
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

- **Expected device latency:** 10 ms Lookahead, about 480 samples at 48 kHz. The exact value: _to record_.
- **Measured offset of C:** _to record_.
- **Finding:** _to record_. Either Live compensates (offset 0 within tolerance), or the offset equals the device latency.
- **Offset source:** _to record_. If Live doesn't compensate, record whether the LOM exposes device latency, as checked with a throwaway `live.object` patch, and rerun with `--offset`.

## Identity (Decision 3, REQ-5)

The check, for each format:

1. Load the format on a track, without Configure Mode.
2. Check that "Probe ID" appears in the device's parameter list.
3. Read its value with a throwaway Max for Live patch: `live.path live_set tracks <n> devices <m>`, then `live.object`, `get parameters`, then `get name` and `get value` on each parameter.
4. Compare the value with the `probe_tag` in `capture.json`.

| Format | Shown without Configure Mode | Read through the LOM | Value matches `probe_tag` | Fallback used |
| --- | --- | --- | --- | --- |
| VST3 | | | | |
| AU | | | | |

If Live hides the parameter, try the Decision 3 fallbacks in order: the parameter's display string, then the plug-in's name.

## Bandwidth (NFR)

- **Setup:** 8 stereo tracks, each playing the click with an MC Probe, at 48 kHz and a 128-sample buffer.
- **Capture:** `--seconds 60` with the loop off, and `--probes 8`.

| Probes | Rate | Buffer | Length | Dropped frames | Sequence gaps | Gaps | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | 48 kHz | 128 | 60 s | | | | |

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

_Go or stop, following the plan's "After Phase 4" decision point._
