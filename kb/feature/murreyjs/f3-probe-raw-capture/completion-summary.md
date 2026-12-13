# F3 Probe Raw-Mode Capture Completion Summary

**Branch:** `murreyjs/f3-probe-raw-capture`<br>
**Base Branch:** `main`<br>
**Date:** 2026-12-13<br>
**Author:** Joseph Murrey

---

## Overview

F3 makes the JUCE probe stream time-stamped audio over loopback TCP to a capture receiver in the analyzer, which writes one aligned float32 WAV per probe plus a JSON sidecar. It was the project's biggest technical risk: every later measurement compares tracks over the same window, which only works if probes on different tracks line up to the sample. F3 answered that in Live 11 on macOS before building more on top of it.

The answer is **go**. Probes line up at +0.0 samples against a ±1 sample tolerance at 44.1 and 48 kHz, at buffers of 64 to 1024, through tempo ramps both ways and a buffer change while playing. The only correction needed is a per-probe offset for latency before the probe on its track, which the Live API reports. The `plugin~` fallback isn't needed. Two things are carried forward: probe-to-track identity (Live 11 hides the Probe ID parameter, so this moves to F7) and the AU check in Live (F12). Windows in Live is deferred under Decision 9. The spec is F3 in `docs/IMPLEMENTATION.md` §3. The choices are Decisions 1–11 in [goals.md](goals.md), and the in-Live results are in [phase-4-results.md](phase-4-results.md). There are no related GitHub issues.

## What Changed

### High-Level Summary

- **Probe:** a lock-free SPSC capture ring on the audio thread, a sender thread with a reconnecting TCP client, a saved instance UUID with a 20-bit Probe ID tag, and `reassign_id` handling for duplicated probes.
- **Contracts:** `probe_tag` in `handshake` and a new `reassign_id` analyzer message, both minor-version additions with fixtures and regenerated types.
- **Analyzer:** the `mixcompanion.capture` package (asyncio receiver, per-probe sessions, aligner, WAV and sidecar writer) and the `mixcompanion-capture` CLI.
- **Harness host:** `probe/harness/`, a JUCE console app with a scripted play head, and `tests/e2e/capture.sh`, which runs it against the real receiver in CI on macOS and Windows.
- **Tools and CI:** `tools/measure_alignment.py` for cross-correlation offsets, `tools/check-tidy.sh` and a clang-tidy CI job, and the e2e step in the `probe` job.
- **Docs:** `probe/README.md`, a capture section in `analyzer/README.md`, dated `PROTOCOL.md` notes, and dated F3 answers in `docs/IMPLEMENTATION.md` §3 and §6.

### Detailed Changes

#### Probe (`probe/`)

- `src/CaptureRing.h`: a header-only, JUCE-free SPSC ring of block slots, each holding the stamp (sequence, `time_in_samples`, `ppq_position`, tempo, `is_playing`, frame count) and samples. It's sized in `prepareToPlay` for at least 2 seconds. A full ring drops the block and counts it.
- `src/PluginProcessor.{h,cpp}`: `processBlock` reads the buffer into the ring when armed and checks a single atomic when disarmed. Pass-through stays bit-exact. The processor saves the instance UUID in its state and exposes the non-automatable "Probe ID" parameter, and it resets that value if a host writes to it.
- `src/AudioFrameWriter.h`: builds `Protocol.h` audio frames from ring slots, one frame per host block.
- `src/Sender.{h,cpp}`: the sender thread. It connects to `127.0.0.1:47800` with `TCP_NODELAY`, sends `handshake` first, obeys `arm`, `disarm`, `ping` and `reassign_id`, sends a heartbeat with the drop count about once a second while armed, and reconnects with backoff. It sleeps while idle.
- `src/ProbeMessages.{h,cpp}`: JSON control messages, built and parsed off the audio thread.
- `CMakeLists.txt`: a `ProbeCore` test target that needs no JUCE, `ProbeTests` covering the processor and the sender, and the `ProbeHarness` console app.
- `.clang-tidy` and `tests/.clang-tidy`: correctness-focused checks, with no style rules that fight clang-format (F1 Decision 10).

#### Contracts (`schemas/`)

- `handshake.schema.json` gains an optional `probe_tag` (0 to 2^20 − 1).
- `reassign-id.schema.json` is new and is added to `analyzer-message`.
- New valid and invalid fixtures, regenerated pydantic models and TS types, and dated notes in `PROTOCOL.md` on the transport and on Live 11's tempo-dependent `time_in_samples`.

#### Analyzer (`analyzer/`)

- `capture/stream.py`: reads length-prefixed frames from an asyncio stream with the F2 codec.
- `capture/server.py`: the asyncio TCP server. It validates every message against the contracts, arms and disarms probes, detects duplicate UUIDs and sends `reassign_id`, and drops any connection that sends an invalid frame.
- `capture/session.py`: per-probe state. It records sequence gaps, drops and heartbeats.
- `capture/align.py`: anchors each probe at its first playing block and places blocks end to end. It re-anchors only after a stop or a sequence gap, finds loop wraps from `ppq_position`, applies per-probe latency offsets, and cuts every probe to the common song range. It refuses mixed sample rates and captures under 1 second.
- `capture/writer.py` and `capture/wav.py`: write the float32 WAVs named by probe instance ID, and `capture.json` with the start, length, rate, gaps, drops, offset and tempo range of each probe.
- `capture/cli.py`: `mixcompanion-capture --out <dir>`, with `--seconds`, `--probes`, `--offset`, `--timeout` and `--port`.
- New dependencies: numpy and soundfile at runtime, hypothesis for dev.

#### Harness, tests and tools

- `probe/harness/`: `HarnessScript` reads a JSON play script (block sizes, tempo, one loop, a re-prepare), `ScriptedPlayHead` feeds it to the processor, and `Main.cpp` plays from arm until disarm.
- `tests/e2e/capture_e2e.py` and `capture.sh`: start the receiver and two harnesses, then check that the received WAVs are bit-exact against the generated signal, and that pass-through is bit-exact. They run the `loop-live` scenario (loop wraps, tempo change, block-size changes, re-prepare, Live-like positions) and the `span-exact` scenario.
- `tools/measure_alignment.py`: measures the sub-sample offset between two WAVs by cross-correlation.
- `tools/check-tidy.sh`: runs clang-tidy over `probe/src`, the harness and the tests from a compile database.
- `.github/workflows/ci.yml`: an e2e step in the `probe` job on macOS and Windows, a new `tidy` job, and ruff and pytest coverage for `tests/e2e` and the new tool.

### New Files

- `probe/src/CaptureRing.h`, `AudioFrameWriter.h`, `Sender.{h,cpp}`, `ProbeMessages.{h,cpp}`: capture path
- `probe/harness/{Main.cpp,HarnessScript.{h,cpp},ScriptedPlayHead.{h,cpp}}`: harness host
- `probe/tests/{IdentityTest,MessagesTest,ProcessorCaptureTest,SenderTest}.cpp`, `AllocationCounter.{h,cpp}`, `LoopbackServer.h`, `TestHelpers.h`: processor and sender tests
- `probe/tests/core/{CaptureRingTest,AudioFrameWriterTest}.cpp`, `probe/tests/harness/{HarnessScriptTest,ScriptedPlayHeadTest}.cpp`: core and harness tests
- `probe/.clang-tidy`, `probe/tests/.clang-tidy`: clang-tidy config
- `schemas/probe-protocol/v0/reassign-id.schema.json` and new fixtures under `schemas/fixtures/`
- `analyzer/src/mixcompanion/capture/{align,cli,server,session,stream,wav,writer}.py`: receiver and CLI
- `analyzer/tests/capture/*.py`: receiver tests and a Python fake probe
- Generated `reassign_id` models and types in the analyzer and the companion
- `tests/e2e/{capture.sh,capture_e2e.py,scripts/*.json}`: harness e2e test
- `tools/measure_alignment.py`, `tools/tests/test_measure_alignment.py`, `tools/check-tidy.sh`
- `kb/feature/murreyjs/f3-probe-raw-capture/{goals,plan,phase-4-results,completion-summary}.md`: LEAP workflow files

### Modified Files

- `probe/src/PluginProcessor.{h,cpp}`: capture, identity, state
- `probe/CMakeLists.txt`: new targets
- `probe/tests/PassThroughTest.cpp`, `probe/tests/contracts/ProbeFrameTest.cpp`: updated for the new processor and `probe_tag`
- `schemas/probe-protocol/v0/{handshake,analyzer-message}.schema.json`, `PROTOCOL.md`: contract additions and notes
- Generated analyzer models and companion types for `handshake` and `analyzer-message`
- `analyzer/pyproject.toml`, `analyzer/uv.lock`: numpy, soundfile, hypothesis, and the CLI entry point
- `.github/workflows/ci.yml`: e2e step, `tidy` job, tools lint and test scope
- `tools/fetch-pluginval.sh`: unzips with Windows' `tar.exe` when Git Bash has no `unzip`
- `THIRD_PARTY.md`: numpy, soundfile (with its bundled libsndfile under LGPL), hypothesis
- `.gitignore`: ignores `/captures/`, the in-Live capture output
- `README.md`, `probe/README.md`, `analyzer/README.md`: F3 status, capture docs
- `docs/IMPLEMENTATION.md`: dated F3 update in §3, dated answers to §6 Q1, Q2, Q4 and Q5, and `###` headings in §6 and §7 for the linter
- `docs/ADR.md`: standalone bold labels turned into `###` headings for the linter (wording unchanged)

### Deleted Files

- `probe/harness/.gitkeep`, `tests/e2e/.gitkeep`: placeholders replaced by real files

## Key Implementation Details

### Live 11's sample position follows tempo

Live 11 reports `time_in_samples` as the beat position converted at the *current* tempo, so it jumps at every tempo step even though the audio has no break (run r5). The aligner therefore anchors once per pass and places blocks end to end, and it finds loop wraps from `ppq_position`, because a tempo increase also moves `time_in_samples` backwards. Decision 7 records this, dated 2026-12-11.

### Latency before the probe isn't compensated

A probe after a 10 ms Lookahead Compressor was late by exactly 480 samples at 48 kHz and 441 at 44.1 kHz. The fix is a per-probe offset equal to the sum of the Live API's `latency_in_samples` for the devices before the probe. F7 supplies it automatically. Until then the CLI takes `--offset`.

### Identity

Live 11 leaves a non-automatable VST3 parameter out of both the device panel and the LOM, so the Probe ID can't be read. The Decision 3 fallbacks don't help. The next option is to make Probe ID automatable, which F7 owns. Duplicate handling with `reassign_id` was checked in Live and works.

### Architecture Changes

- The analyzer listens on loopback TCP, and probes connect as clients (Decisions 1 and 2).
- The probe now runs a sender thread next to the audio thread. Only the ring crosses between them, and the audio thread still does no allocation, locks or I/O.

## Testing

### Test Coverage

Analyzer (pytest-cov, `src` and `tests`):

- **Line Coverage:** 98.0% total
- **Statement Coverage:** 98.7% (1,624 of 1,646)
- **Branch Coverage:** 93.7% (223 of 238)
- **Per module:** `align` 98%, `cli` 96%, `server` 93%, `session` 98%, and `stream`, `wav` and `writer` 100%

The Level 1 baseline is met. The C++ probe has no coverage tool, so it's covered by the Catch2 suites below, the e2e test and pluginval.

### Test Strategy

- **Probe unit tests (Catch2):** ring wrap, full, empty, variable block sizes and a two-thread stress test; frame building decoded back with `Protocol.h`; message building and parsing; sender protocol order, heartbeats, reconnects and `reassign_id` against a loopback server; and an allocation-counting hook around the capture path.
- **Analyzer tests:** handshake order, out-of-order and invalid messages, sequence gaps, loop-wrap splitting, mixed sample rates, staggered starts, tempo jumps and duplicate UUIDs, all against a Python fake probe. The aligner also has hypothesis property tests.
- **End to end:** two harness hosts stream to the real receiver. The received WAVs and the pass-through are checked bit-exact in CI on macOS and Windows.
- **In Live (manual, macOS):** the click alignment runs, the latency run, the identity check and the 8-probe bandwidth run in [phase-4-results.md](phase-4-results.md).

### Test Results

- **Analyzer:** 467 passed (71 new in `tests/capture`).
- **Probe ctest:** 3 of 3 suites pass (`ProbeProcessor`, `ProbeCore`, `ProbeFrameContract`), with 70 new or changed Catch2 test cases.
- **`tools/tests`:** 30 passed (8 new for `measure_alignment.py`).
- **`tests/e2e/capture.sh`:** both scenarios pass.
- **`tests/contracts/run.sh` and `tools/check_third_party.py`:** pass.
- **pluginval at strictness 5 (VST3):** SUCCESS.
- **Lint and static analysis:** clang-format and clang-tidy clean (17 files). ruff and pyright clean. check-md clean on every tracked Markdown file outside `leap/`.
- **CI:** run 49134004465 on `02a0488`, all 10 jobs green.

### Click Alignment Results (§5 "Capture alignment" gate)

| Run | Rate | Buffer | Condition | A–B | A–C | B–C |
| --- | --- | --- | --- | --- | --- | --- |
| r1 | 48 kHz | 64 | steady, no offset | +0.0 | +480.0 | +480.0 |
| r2 | 48 kHz | 256 | `--offset C=480` | +0.0 | +0.0 | +0.0 |
| r3 | 48 kHz | 1024 | `--offset C=480` | +0.0 | +0.0 | +0.0 |
| r4 | 44.1 kHz | 256 | steady, no offset | +0.0 | +441.0 | +441.0 |
| r5 rerun | 48 kHz | 256 | 120 down to 90 BPM, offset | +0.0 | +0.0 | +0.0 |
| r5b | 48 kHz | 256 | 120 to 90 and back, offset | +0.0 | +0.0 | +0.0 |
| r6 | 48 kHz | 256 then 512 | buffer change while playing, offset | +0.0 | +0.0 | +0.0 |

Track C has a 10 ms Lookahead Compressor before its probe. The uncompensated runs (r1, r4) show exactly the device latency. Bandwidth: 8 stereo probes at 48 kHz with a 128-sample buffer ran for 60 s with 0 drops and 0 gaps.

## Documentation

### Structured API Documentation

- Doc comments on `CaptureRing`, `AudioFrameWriter`, `Sender`, `ProbeMessages` and the processor's capture members.
- Docstrings on the public API of `mixcompanion.capture`: the server, the session, the aligner, the writer and the CLI.

### Implementation Documentation

- `probe/README.md`: install, how capture works (ring, sender, threads, port), the ctest suites, the harness and e2e test, and the click-test set.
- `analyzer/README.md`: the capture CLI and its options, alignment, latency offsets, `capture.json` fields and `measure_alignment.py`.
- `schemas/probe-protocol/v0/PROTOCOL.md`: dated notes on the transport, tempo-dependent positions and Live hiding Probe ID.

### Source Comments

- The real-time rules are commented where they apply: what the audio thread may touch, and why the ring drops rather than waits.
- The aligner comments explain why it places blocks end to end and finds wraps from `ppq_position`.

### Usage Documentation

- Capture usage is in `analyzer/README.md#capture-f3`. Running the harness and e2e test is in `probe/README.md`.

## Permanent Documentation Assessment

### Documentation Preserved

- `docs/IMPLEMENTATION.md`: the F3 results, the Windows and AU deferrals, and dated answers to §6 Q1 (not resolved, moved to F7), Q2 (no compensation, Live API offset), Q4 (loopback TCP) and the F3 part of Q5 (window rules, tempo-dependent positions).
- `schemas/probe-protocol/v0/PROTOCOL.md`: the transport and Live 11's play-head behaviour, kept with the contract.
- `probe/README.md` and `analyzer/README.md`: the lasting how-to for capture and the click test.
- No new ADR. F3 confirmed ADR-003 (native JUCE probes), so the fallback isn't taken.

## Breaking Changes

None. The contract changes are minor-version additions: `probe_tag` is optional and `reassign_id` is a new message.

## Migration Guide

No action required. To use capture, reinstall the probe VST3 (see `probe/README.md`) and run `uv sync` in `analyzer/` to get numpy and soundfile.

## Known Limitations

- **Identity isn't solved.** Live 11 hides the non-automatable Probe ID. Captures identify probes by UUID and tag, not by track. Making Probe ID automatable is next, owned by F7.
- **Latency offsets are manual until F7.** `--offset PROBE_ID=SAMPLES` must be given for probes with latency before them on their track.
- **AU in Live is deferred to F12.** The AU passes `auval`, but macOS didn't register it for Live's scan.
- **Windows in Live is deferred** (Decision 9). Windows gets the build, pluginval and the e2e test in CI.
- **`--seconds` under tempo automation** uses Live's sample positions to decide when N seconds have passed, so it can stop a little early or late. This is an edge case, since the developer works at a constant tempo.
- **Capture positions under tempo changes are counted samples**, not Live's beat-derived positions. Mapping bars to samples waits for F8.

## Future Work

- F7: make Probe ID automatable and read it in the companion's `probe_map`, and supply per-probe latency offsets from the Live API.
- F8: transport control and bar-based capture sections.
- F12: the AU check in Live, and the Windows in-Live checks if they haven't run before then.

## Performance Impact

- **Audio thread:** one atomic load when disarmed. When armed, a copy into a preallocated ring, with no allocation (checked by the allocation-counting tests).
- **Bandwidth:** about 3.1 MB/s for 8 stereo probes at 48 kHz, with no drops at a 128-sample buffer.
- **Idle:** disarmed probes send only the handshake and pongs, and the sender thread sleeps.
- **Impact:** neutral on pass-through, which stays bit-exact.

## Related Issues

None. F3 is tracked in `docs/IMPLEMENTATION.md` §3.

## Verification Steps

1. Check out the branch: `git checkout murreyjs/f3-probe-raw-capture`
2. Build the probe: `cmake -S probe -B probe/build -DCMAKE_BUILD_TYPE=Release && cmake --build probe/build --config Release --parallel 4`
3. Probe tests: `ctest --test-dir probe/build -C Release --output-on-failure`
4. End to end: `tests/e2e/capture.sh`
5. Analyzer tests with coverage: `cd analyzer && uv run pytest --cov --cov-branch`
6. Contracts and licenses: `tests/contracts/run.sh` and `uv run --no-project --python 3.12 tools/check_third_party.py`
7. In Live (optional, macOS): build the click set from `probe/README.md`, press play, and run `uv run mixcompanion-capture --out ../captures/check` from `analyzer/`, then `tools/measure_alignment.py` on two of the WAVs.
