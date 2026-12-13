# F3 Probe Raw-Mode Capture

**Branch:** `murreyjs/f3-probe-raw-capture`<br>
**Base Branch:** `main`<br>
**Completion Summary:** [`kb/feature/murreyjs/f3-probe-raw-capture/completion-summary.md`](completion-summary.md)

---

## Summary

F3 makes the JUCE probe stream time-stamped audio over loopback TCP to a new capture receiver in the analyzer. The receiver writes one aligned float32 WAV per probe plus a `capture.json` sidecar. This was the project's main technical risk, and the answer is **go**: in Live 11 on macOS, probes line up at +0.0 samples against a ±1 sample tolerance once a latency offset is applied, so the ADR-003 `plugin~` fallback isn't needed. That meets the F3 "Done when" in §3, with Windows in Live deferred (Decision 9).

## Key Changes

- **Probe (`probe/src/`):**
  - `CaptureRing.h` is a lock-free SPSC ring sized in `prepareToPlay`. The audio thread copies into it when armed and checks one atomic when disarmed. Pass-through stays bit-exact.
  - `Sender` is a sender thread with a reconnecting TCP client. It handles handshake, `arm`, `disarm`, `ping`, `reassign_id` and heartbeats.
  - Each probe saves an instance UUID and exposes a 20-bit "Probe ID" tag.
  - clang-tidy is on, with a new `tidy` CI job.
- **Contracts:** minor-version additions only. `handshake` gains an optional `probe_tag`, and the new `reassign_id` message renames a duplicated probe.
- **Analyzer (`mixcompanion.capture`):**
  - An asyncio receiver, per-probe sessions, an aligner and a WAV and sidecar writer.
  - The `mixcompanion-capture` CLI.
  - New dependencies: numpy and soundfile at runtime, hypothesis for dev. All are in `THIRD_PARTY.md`.
- **Harness host (`probe/harness/`):** a JUCE console app with a scripted play head. `tests/e2e/capture.sh` runs two harnesses against the real receiver in the `probe` CI job on macOS and Windows.
- **Tools:** `tools/measure_alignment.py` (cross-correlation offsets) and `tools/check-tidy.sh`.
- **Docs:** `probe/README.md`, a capture section in `analyzer/README.md`, dated `PROTOCOL.md` notes, and dated F3 answers to §6 Q1, Q2, Q4 and Q5 in `docs/IMPLEMENTATION.md`. `docs/ADR.md` gets lint-only heading fixes.

## Findings from Live 11

- **Alignment:** +0.0 samples at 44.1 and 48 kHz, at buffers of 64 to 1024, through tempo ramps both ways and a buffer change while playing. 8 stereo probes at 48 kHz with a 128-sample buffer ran 60 s with no drops.
- **Latency (§6 Q2):** Live doesn't compensate the play head for devices before a probe. A probe after a Compressor with 10 ms Lookahead was late by exactly 480 samples. The fix is a per-probe offset taken from the Live API's `latency_in_samples`, which F7 will supply. Until then the CLI takes `--offset`.
- **Tempo:** Live 11's `time_in_samples` follows the current tempo and jumps at every tempo step. The aligner therefore places blocks end to end and finds loop wraps from `ppq_position` (Decision 7, updated).
- **Identity (§6 Q1): not solved.** Live 11 hides the non-automatable Probe ID from the device panel and the Live API. The next option is to make Probe ID automatable, which F7 owns. The AU check in Live is deferred to F12.

## Testing

- **Analyzer coverage:** 98.7% of statements and 93.7% of branches. 467 tests pass, 71 of them new for capture, including hypothesis property tests for the aligner.
- **Probe:** ctest 3 of 3 suites pass, with 70 new or changed Catch2 cases. They cover the ring, frames, messages and sender, and an allocation-counting hook checks the capture path.
- **End to end:** the received WAVs and the pass-through are bit-exact in both scenarios, in CI on macOS and Windows.
- **Other checks:** pluginval at strictness 5, `tests/contracts/run.sh` and `tools/check_third_party.py` pass. `tools/tests` has 30 passing tests.
- **CI:** run 49134004465, all 10 jobs green.

## Breaking Changes

None. `probe_tag` is optional and `reassign_id` is a new message.

## Review Focus

- **Real-time safety** in `probe/src/CaptureRing.h` and `PluginProcessor.cpp` `processBlock`.
- **The aligner** (`analyzer/src/mixcompanion/capture/align.py`): anchoring, wrap detection from `ppq_position`, offsets, and the cut to the common range.
- **The open items:** identity, AU and Windows in Live. Each is recorded in `docs/IMPLEMENTATION.md` with an owner (F7 or F12).

## How to Verify

1. Check out the branch: `git checkout murreyjs/f3-probe-raw-capture`
2. Build the probe: `cmake -S probe -B probe/build -DCMAKE_BUILD_TYPE=Release && cmake --build probe/build --config Release --parallel 4`
3. Run the probe tests and the e2e test: `ctest --test-dir probe/build -C Release --output-on-failure`, then `tests/e2e/capture.sh`
4. Run the analyzer tests: `cd analyzer && uv run pytest --cov --cov-branch`

---

**For full implementation details, test strategy, the per-run Live results and documentation:** see [`completion-summary.md`](completion-summary.md) and [`phase-4-results.md`](phase-4-results.md) in the feature directory.
