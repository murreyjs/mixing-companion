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
- **Probe tags:** track A `_`, track B `_`, track C (Glue Compressor, Lookahead 3 ms) `_`.

Each run follows the same steps:

1. The developer sets Live up for the run and starts playback.
2. The agent runs `uv run mixcompanion-capture --out ../captures/<run>` from `analyzer/`.
3. The agent runs `measure_alignment.py` for the pairs A–B, A–C and B–C.
4. The agent records the offsets, the verdicts and the sidecar's drops and gaps below.

A positive offset means probe B is late against probe A. The tolerance is ±1 sample (Decision 6).

## Click Alignment Runs

| Run | Rate | Buffer | Condition | A–B | A–C | B–C | Drops/gaps | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| r1 | 48 kHz | 64 | steady 120 BPM | | | | | |
| r2 | 48 kHz | 256 | steady 120 BPM | | | | | |
| r3 | 48 kHz | 1024 | steady 120 BPM | | | | | |
| r4 | 44.1 kHz | 256 | steady 120 BPM | | | | | |
| r5 | 48 kHz | 256 | tempo automation inside the loop (120 to 90 BPM) | | | | | |
| r6 | 48 kHz | 256 then 512 | buffer size changed with Live running, then captured again | | | | | |

The A–C and B–C columns are the latency track against the plain tracks.

## Latency Compensation (Decision 5)

- **Expected device latency:** 3 ms Lookahead, about 144 samples at 48 kHz. Live's device title bar or the track delay shows the exact value: _to record_.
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

- _Anything unexpected in Live: the sender thread, CPU, reconnects, or warnings._

## Decision

_Go or stop, following the plan's "After Phase 4" decision point._
